"""
Chapter-wise character extraction: read every window of every section, then
merge the per-window findings into one cast.

    sections (chapters.py) ──► windows (~11k chars) ──► LLM notes per window
                                                         (characters + summary)
                                    ──► merge by normalised name / aliases
                                    ──► drop the author, rank, cap

Calls run a few at a time on task="bulk", which rotates across Groq models
(each has its own free-tier budget) and spills onto the local model when all
of them are rate-limited.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.core.config import settings
from app.services import db
from app.services.chapters import Section
from app.services.llm_client import LLMError, chat_completion

logger = logging.getLogger(__name__)

PARALLEL_CALLS = 3
# Bump when WINDOW_PROMPT or the expected JSON changes: old cache entries then stop matching.
PROMPT_VERSION = "window-v2"
MAX_CAST = 40

WINDOW_PROMPT = """You are a careful literary analyst reading ONE part of a book.

Book: {title}{by_author}
Section: "{section}"{part}  (part {n} of {total} of this section)
{frame_note}
List the PEOPLE who actually appear in this text: who act, speak, or are described in it.
Respond with ONLY a JSON object:
{{
  "section_summary": "2-3 sentences on what happens in this part",
  "characters": [
    {{
      "name": "fullest personal name, WITHOUT rank or honorific (e.g. 'Abdul Hamid', not 'CQMH Abdul Hamid')",
      "aliases": ["other names, ranks+name, nicknames used in the text"],
      "role": "central | major | minor",
      "personality_summary": "1-2 sentences, from evidence in this text",
      "speech_style": "1 sentence: how they talk (quote a phrase if shown)",
      "known_backstory": "up to 3 short facts this text states about their life",
      "key_relationships": "1 sentence on ties to other named people",
      "unresolved_questions": "what the text hints at but never states; '' if none"
    }}
  ]
}}
Rules:
- "central" = the person this section is mainly about. "minor" = briefly mentioned.
- For "minor" people give ONLY name, aliases and role; leave the other fields as "".
- Be concise: this is notes, not prose.
- Do NOT include {author_rule}people only listed by name, or groups ("the enemy", "the villagers").
- Use only what this text supports. Do not invent facts."""

RANKS = (
    "company quartermaster havildar|company havildar major|quartermaster havildar|havildar major|cqmh|chm|"
    "lance naik|lance havildar|second lieutenant|2nd lieutenant|flying officer|flight lieutenant|"
    "lieutenant colonel|lt col|lieutenant general|lt gen|major general|maj gen|brigadier general|"
    "subedar major|naib subedar|sub maj|"
    "lieutenant|lt|captain|capt|major|maj|colonel|col|brigadier|brig|general|gen|field marshal|"
    "subedar|sub|havildar|hav|naik|nk|sepoy|grenadier|rifleman|rfn|sowar|signalman|gunner|"
    "sergeant|sgt|corporal|cpl|private|pvt|commander|admiral|"
    "mr|mrs|ms|miss|dr|sir|lady|lord|shri|smt|sri|param vir chakra|pvc|retd|retired"
)
_RANK_RE = re.compile(rf"^(?:(?:{RANKS})\.?\s+)+", re.I)


def _norm(name: str) -> str:
    n = re.sub(r"\(.*?\)", " ", name or "")
    n = re.sub(r"[^\w\s'-]", " ", n.lower())
    n = re.sub(r"\s+", " ", n).strip()
    prev = None
    while prev != n:
        prev = n
        n = _RANK_RE.sub("", n).strip()
    n = re.sub(r"\b(pvc|retd)\b", "", n).strip()
    return re.sub(r"\s+", " ", n)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "character"


def _same_person(a: str, b: str) -> bool:
    """Normalised-name match, tolerant of transliteration (Jadunath/Yadunath)."""
    if not a or not b:
        return False
    if a == b:
        return True
    ta, tb = a.split(), b.split()
    # one name contains the other ("abdul hamid" vs "hamid" only if surname-only and unique-ish)
    if len(ta) >= 2 and len(tb) >= 2 and ta[-1] == tb[-1]:
        if difflib.SequenceMatcher(None, ta[0], tb[0]).ratio() >= 0.8:
            return True
    if len(ta) >= 2 and len(tb) >= 2 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.9:
        return True
    # "manoj pandey" vs "manoj kumar pandey"
    if len(ta) >= 2 and len(tb) >= 2 and ta[0] == tb[0] and ta[-1] == tb[-1]:
        return True
    # "a b tarapore" vs "ardeshir burzorji tarapore"
    if len(ta) >= 2 and len(tb) >= 2 and ta[-1] == tb[-1]:
        for short, long_ in ((ta, tb), (tb, ta)):
            if all(len(t) == 1 for t in short[:-1]) and [t[0] for t in long_[:-1]][: len(short) - 1] == short[:-1]:
                return True
    return False


GENERIC_ALIASES = {
    "co", "oc", "cO", "brother", "sir", "saab", "sahab", "sahib", "the brave", "soldier", "commander", "officer",
    "captain", "major", "colonel", "general", "subedar", "havildar", "naik", "sepoy", "father", "mother", "son",
    "husband", "wife", "the young officer", "the officer", "the soldier", "he", "she", "him", "her",
}


def _clean_aliases(name: str, aliases: set[str]) -> list[str]:
    """Drop generic labels, guesses and other people's ranks; keep real name variants and nicknames."""
    name_tokens = set(_norm(name).split())
    keep = []
    for a in aliases:
        a = a.strip()
        low = a.lower()
        if not a or low == name.lower() or "(" in a or "implied" in low or low in GENERIC_ALIASES or not _norm(a):
            continue
        if any(w in low for w in (" soldier", " commander", "company commander", "the enemy")):
            continue
        a_tokens = set(_norm(a).split())
        if a_tokens & (RELATION_TOKENS - name_tokens) or low.startswith(("mrs ", "mrs. ")):
            continue
        shares = bool((a_tokens & name_tokens) - COMMON_TOKENS) or bool(a_tokens and a_tokens <= name_tokens)
        nickname = len(a.split()) == 1 and a[:1].isupper() and len(a) <= 12 and _norm(a) not in GENERIC_ALIASES
        if shares or nickname:
            keep.append(a)
    return sorted(set(keep), key=lambda x: (len(x), x))[:8]


def _title_is_person(title: str, keys: set[str]) -> bool:
    """Is this chapter titled with this person's name? Looser than merging
    (surname-only is fine here: a chapter title names one person)."""
    t = _norm(title)
    tt = set(t.split())
    if not tt or len(tt) > 5:
        return False
    return any(k and (_same_person(t, k) or set(k.split()) <= tt or tt <= set(k.split())) for k in keys)


def _is_author(name: str, author: str) -> bool:
    if not author:
        return False
    a, n = set(_norm(author).split()), set(_norm(name).split())
    return bool(a) and (a <= n or (len(n) >= 2 and n <= a))


TEXT_FIELDS = ("personality_summary", "speech_style", "known_backstory", "key_relationships", "unresolved_questions")


def _as_text(v) -> str:
    """Models sometimes return a list where we asked for prose."""
    if isinstance(v, list):
        return "; ".join(str(x).strip() for x in v if str(x).strip())
    if isinstance(v, dict):
        return "; ".join(f"{k}: {x}" for k, x in v.items())
    return "" if v is None else str(v)


def _parse(raw: str) -> dict:
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("not an object")
    chars = data.get("characters") or []
    clean = []
    for c in chars:
        if isinstance(c, dict) and str(c.get("name", "")).strip():
            for f in TEXT_FIELDS:
                if f in c:
                    c[f] = _as_text(c[f])
            clean.append(c)
    data["characters"] = clean
    if "section_summary" in data:
        data["section_summary"] = _as_text(data["section_summary"])
    return data


def _read_window(meta: dict, section: Section, n: int, total: int, text: str) -> dict:
    author = meta.get("author") or ""
    system = WINDOW_PROMPT.format(
        title=meta.get("title") or "Unknown",
        by_author=f" by {author}" if author else "",
        section=section.title,
        part=f" — in \"{section.part}\"" if section.part else "",
        n=n,
        total=total,
        frame_note=(
            "This section is the AUTHOR'S OWN introduction/preface, not the story itself.\n" if section.kind == "frame" else ""
        ),
        author_rule=f"the book's author ({author}) or the narrator speaking as the author, " if author else "the author or a narrator speaking as the author, ",
    )
    # Content-addressed cache: the same window of the same book (re-upload, retry,
    # another user) is never sent to the LLM twice.
    key = hashlib.sha256(chr(10).join((PROMPT_VERSION, system, text)).encode("utf-8")).hexdigest()
    cached = db.cache_get(key)
    if cached:
        try:
            data = _parse(cached)
            data["_cached"] = True
            return data
        except (ValueError, json.JSONDecodeError):
            pass

    last_err: Exception | None = None
    for _ in range(3):
        try:
            raw = chat_completion(system, f"TEXT:\n\n{text}", temperature=0.2, max_tokens=1500, json_mode=True, task="bulk")
            data = _parse(raw)
            db.cache_put(key, json.dumps(data, ensure_ascii=False))
            return data
        except (LLMError, ValueError, json.JSONDecodeError) as e:
            last_err = e
    raise LLMError(f"window {n}/{total} of '{section.title}' failed: {last_err}")


# Surname/very common tokens that must never on their own make two people one.
COMMON_TOKENS = {"singh", "kumar", "sharma", "khan", "devi", "lal", "ram", "rao", "das", "prasad", "kaur", "bahadur", "ali", "mohammad"}
RELATION_TOKENS = {"mrs", "wife", "husband", "widow", "father", "mother", "son", "daughter", "brother", "sister", "uncle", "aunt"}
BAD_NAME_START = ("his ", "her ", "their ", "the ", "a ", "an ", "my ", "our ")


def _bad_name(name: str) -> bool:
    n = name.strip()
    return (
        not n
        or n.lower().startswith(BAD_NAME_START)
        or not any(t[:1].isupper() for t in n.split())
        or len(_norm(n)) < 2
    )


def _merge_keys(name: str, aliases: list[str]) -> set[str]:
    """Keys used to recognise this person elsewhere. Only aliases that are
    clearly variants of *this* name count: a small model sometimes lists other
    people as 'aliases', and trusting those chains different people together."""
    nn = _norm(name)
    keys = {nn} if nn else set()
    nt = set(nn.split())
    for a in aliases:
        an = _norm(a)
        at = set(an.split())
        if not an or at & (RELATION_TOKENS - nt):
            continue
        if len(at) == 1 and next(iter(at)) in COMMON_TOKENS:
            continue
        if at <= nt or nt <= at or _same_person(an, nn):
            keys.add(an)
    return keys


def _merge(findings: list[tuple[Section, dict]], author: str) -> list[dict]:
    rank = {"central": 3, "major": 2, "minor": 1}
    people: list[dict] = []

    def new_person(name: str, anchor_title: str | None = None) -> dict:
        p = {"name": name, "aliases": set(), "_keys": set(), "score": 0, "sections": [], "mentions": 0,
             "best": None, "best_score": -1, "backstory": [], "anchor": anchor_title, "notes": []}
        people.append(p)
        return p

    def matches(p: dict, keys: set[str]) -> bool:
        return any(_same_person(k, pk) for k in keys for pk in p["_keys"])

    entries = []
    for section, data in findings:
        for c in data.get("characters", []):
            name = str(c.get("name", "")).strip()
            aliases = [str(a).strip() for a in (c.get("aliases") or []) if str(a).strip()]
            if _bad_name(name) or _is_author(name, author) or any(_is_author(a, author) for a in aliases):
                continue
            score = rank.get(str(c.get("role", "minor")).lower().strip(), 1)
            entries.append((section, c, name, aliases, score, _merge_keys(name, aliases)))

    # Pass 1 - anchors: the central person of a chapter titled with their name.
    # Two anchors are never merged, so heroes of different chapters stay apart.
    for section, c, name, aliases, score, keys in entries:
        if score >= 3 and _title_is_person(section.title, keys):
            title_key = _norm(section.title)
            if not any(p["anchor"] and title_key in p["_keys"] for p in people):
                p = new_person(section.title.strip(), anchor_title=section.title.strip())
                p["_keys"].add(title_key)

    # Pass 2 - fold every mention into an anchor or a regular person.
    anchor_by_title = {_norm(p["anchor"]): p for p in people if p["anchor"]}

    def single_token_anchor(name: str) -> dict | None:
        """'Manoj' / 'Arun' -> the one anchor whose name has that token."""
        t = _norm(name).split()
        if len(t) != 1 or t[0] in COMMON_TOKENS:
            return None
        hits = [p for p in anchor_by_title.values() if t[0] in _norm(p["anchor"]).split()]
        return hits[0] if len(hits) == 1 else None

    for section, c, name, aliases, score, keys in entries:
        trust_aliases = True
        if score >= 3 and _title_is_person(section.title, keys):
            p = anchor_by_title[_norm(section.title)]  # the hero of their own chapter
        else:
            anchors = [q for q in anchor_by_title.values() if matches(q, keys)]
            if len(anchors) > 1:  # ambiguous: trust the name itself, not its aliases
                anchors = [q for q in anchors if matches(q, {_norm(name)})]
            if len(anchors) == 1:
                p = anchors[0]
            elif anchors:
                continue  # still ambiguous; dropping one mention beats merging two heroes
            else:
                p = single_token_anchor(name)
                if p is not None:
                    trust_aliases = False  # weak match: take the mention, not its alias list
                else:
                    p = next((q for q in people if not q["anchor"] and matches(q, keys)), None) or new_person(name)

        own = bool(p["anchor"]) and section.title.strip() == p["anchor"]
        if trust_aliases:
            p["_keys"].update(keys)
            # Name variants always; one-word nicknames ("Adi", "Somi") only from their own chapter.
            name_tokens = set(_norm(name).split()) - COMMON_TOKENS
            p["aliases"].update(
                a for a in aliases
                if _norm(a) in keys or (own and (len(a.split()) == 1 or set(_norm(a).split()) & name_tokens))
            )
        p["aliases"].add(name)
        p["notes"].append((section.idx, c))  # every window's notes, for the per-book wiki
        p["mentions"] += 1
        p["score"] = max(p["score"], score)
        if section.idx not in p["sections"]:
            p["sections"].append(section.idx)
        own_chapter = bool(p["anchor"]) and section.title.strip() == p["anchor"]
        richness = score * 10_000 + len(str(c.get("personality_summary", ""))) + len(str(c.get("known_backstory", "")))
        if own_chapter:  # an anchor's profile should come from their own chapter
            richness += 100_000
        if richness > p["best_score"]:
            p["best_score"], p["best"] = richness, c
            if score >= 2 and not p["anchor"]:
                p["name"] = _clean_display(name)
        bs = str(c.get("known_backstory", "")).strip()
        if bs and bs not in p["backstory"]:
            if own_chapter:
                p["backstory"].insert(0, bs)
            else:
                p["backstory"].append(bs)

    for p in people:
        if p["anchor"]:
            p["score"] = 3
        elif p["score"] >= 3 and len(p["sections"]) < 2:
            p["score"] = 2  # an intro section's main figure is "major", not a lead

    kept = [p for p in people if p["score"] >= 2 or p["mentions"] >= 3]
    kept.sort(key=lambda p: (-p["score"], min(p["sections"]) if p["sections"] else 0, -p["mentions"]))
    kept = kept[: min(MAX_CAST, settings.MAX_CHARACTERS_TO_EXTRACT)]

    cast, used_ids = [], set()
    for p in kept:
        best = p["best"] or {}
        slug = _slug(p["name"])
        base, n = slug, 2
        while slug in used_ids:
            slug, n = f"{base}_{n}", n + 1
        used_ids.add(slug)
        cast.append({
            "id": slug,
            "name": p["name"],
            "aliases": _clean_aliases(p["name"], p["aliases"]),
            "personality_summary": str(best.get("personality_summary", "")).strip(),
            "speech_style": str(best.get("speech_style", "")).strip(),
            "known_backstory": " ".join(p["backstory"][:3])[:1500],
            "key_relationships": str(best.get("key_relationships", "")).strip(),
            "unresolved_questions": str(best.get("unresolved_questions", "") or "").strip(),
            "_sections": sorted(p["sections"]),
            "_central": p["score"] >= 3,
            "_keys": set(p["_keys"]),
            "_notes": list(p["notes"]),
        })
    return cast


def merge_findings(findings: list[tuple[Section, dict]], author: str) -> list[dict]:
    """The cast from the windows read so far (findings in any order)."""
    return _merge(sorted(findings, key=lambda f: f[0].idx), author)


def keys_match(a: set[str], b: set[str], fuzzy: bool = True) -> bool:
    """Do these two sets of merge keys name the same person?"""
    if a & b:
        return True
    return fuzzy and any(_same_person(x, y) for x in a for y in b)


def _clean_display(name: str) -> str:
    stripped = _RANK_RE.sub("", name.strip()).strip()
    return stripped if len(stripped.split()) >= 1 and len(stripped) >= 3 else name.strip()


def read_book(
    sections: list[Section],
    meta: dict,
    on_progress=None,
    findings_out: list | None = None,
    on_partial=None,
) -> tuple[list[dict], dict[int, str]]:
    """Extract the cast from every readable section.

    Returns (characters, {section_idx: summary}). on_progress(done, total, label)
    fires after each window. on_partial(findings) fires after each window that
    was read, with every finding so far, so the caller can publish the cast
    while the rest of the book is still being read. findings_out receives the
    findings even when too many windows fail and LLMError is raised.
    """
    jobs: list[tuple[Section, int, int, str]] = []
    for s in sections:
        if s.kind == "skip":
            continue
        for i, w in enumerate(s.windows, start=1):
            jobs.append((s, i, len(s.windows), w))
    if not jobs:
        return [], {}

    findings: list[tuple[Section, dict]] = []
    summaries: dict[int, list[tuple[int, str]]] = {}
    failures = 0
    done = 0
    cached = 0
    lock = threading.Lock()

    with ThreadPoolExecutor(max_workers=PARALLEL_CALLS, thread_name_prefix="reader") as pool:
        futs = {pool.submit(_read_window, meta, s, n, total, text): (s, n) for s, n, total, text in jobs}
        for fut in as_completed(futs):
            s, n = futs[fut]
            try:
                data = fut.result()
                with lock:
                    findings.append((s, data))
                    if data.get("section_summary"):
                        summaries.setdefault(s.idx, []).append((n, str(data["section_summary"]).strip()))
            except Exception as e:
                failures += 1
                logger.warning("Reading '%s' part %d failed: %s", s.title, n, e)
            done += 1
            ok = fut.exception() is None
            if ok and fut.result().get("_cached"):
                cached += 1
            if on_progress:
                on_progress(done, len(jobs), s.title + (f" · {cached} from cache" if cached else ""))
            if ok and on_partial:
                try:
                    on_partial(list(findings))
                except Exception:  # publishing must never stop the reading
                    logger.exception("on_partial failed")

    findings.sort(key=lambda f: f[0].idx)
    if findings_out is not None:
        findings_out.extend(findings)

    if failures > len(jobs) // 3:
        raise LLMError(f"{failures} of {len(jobs)} parts of the book couldn't be read")
    cast = _merge(findings, meta.get("author") or "")
    joined = {idx: " ".join(t for _, t in sorted(parts)) for idx, parts in summaries.items()}
    return cast, joined
