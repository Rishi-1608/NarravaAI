"""
Per-book wiki in OKF (Open Knowledge Format): Markdown pages with YAML
frontmatter, linked with [[path|label]] wiki-links.

    index.md                     the book, its chapters and its cast
    timeline.md                  what happens, chapter by chapter
    chapters/<NNN>-<slug>.md     summary + who appears
    characters/<id>.md           profile, voice, what each chapter says about
                                 them, relationships, open questions
    relationships/<a>--<b>.md    what the book says about two people's tie

Built from the notes the chapter-wise reader already takes for every window
(book_reader._merge keeps them per person), so the wiki costs no extra LLM
calls. Every fact is tagged with the chapter it came from.

Pages are stored in Postgres (wiki_pages), not on disk: Render's disk is
ephemeral. Each page also gets a plain-text ``prompt`` rendering (links
resolved, frontmatter dropped, capped) that the persona chat uses in place of
the short profile.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass

from app.services.book_reader import COMMON_TOKENS, _norm, _slug

PROMPT_PAGE_CHARS = 4500        # ~1.1k tokens: fits next to 6 passages in the local 6k context
PROMPT_PEOPLE = 8               # linked people summarised under the page
LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


@dataclass
class Page:
    path: str
    kind: str          # index | timeline | chapter | character | relationship
    title: str
    summary: str       # one line, for listings and for linked-person lines in prompts
    content: str       # the OKF document
    prompt: str = ""   # plain-text rendering for the persona prompt ('' = not used in prompts)


def chapter_path(idx: int, title: str) -> str:
    return f"chapters/{idx:03d}-{_slug(title)[:48].strip('_').replace('_', '-')}.md"


def character_path(character_id: str) -> str:
    return f"characters/{character_id}.md"


def _link(path: str, label: str) -> str:
    return f"[[{path.removesuffix('.md')}|{label}]]"


def _yaml_str(v: str) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").strip() + '"'


def _frontmatter(fields: dict) -> str:
    lines = ["---"]
    for k, v in fields.items():
        if isinstance(v, list):
            lines.append(f"{k}: [" + ", ".join(_yaml_str(x) for x in v) + "]")
        elif isinstance(v, (int, float)):
            lines.append(f"{k}: {v}")
        else:
            lines.append(f"{k}: {_yaml_str(v)}")
    lines.append("---")
    return "\n".join(lines)


def _first_sentence(text: str, limit: int = 160) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    m = re.match(r"(.+?[.!?])(\s|$)", t)
    t = m.group(1) if m else t
    return t if len(t) <= limit else t[: limit - 1].rstrip() + "…"


def _clean(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for it in items:
        key = _norm(it)
        if it and key and key not in seen:
            seen.add(key)
            out.append(it)
    return out


def _name_patterns(cast: list[dict], ids: list[str]) -> dict[str, re.Pattern]:
    """Regex per character id matching their name or a distinctive alias.
    One-word names shared by two people ("Manoj") match neither."""
    def names_of(c):
        return {n.strip() for n in {c["name"], *c.get("aliases", [])} if n and n.strip()}

    owners: dict[str, int] = {}
    for c in cast:
        for tok in {t for n in names_of(c) for t in _norm(n).split()}:
            owners[tok] = owners.get(tok, 0) + 1

    pats = {}
    for c, cid in zip(cast, ids):
        keep = []
        for n in names_of(c):
            toks = _norm(n).split()
            if len(n) < 3 or not toks:
                continue
            if len(toks) == 1 and (toks[0] in COMMON_TOKENS or owners.get(toks[0], 0) > 1):
                continue
            keep.append(re.escape(n))
        if keep:
            pats[cid] = re.compile(r"\b(" + "|".join(sorted(keep, key=len, reverse=True)) + r")\b", re.I)
    return pats


def to_plain(markdown: str) -> str:
    """Prompt rendering: no frontmatter, links as their labels."""
    body = re.sub(r"\A---\n.*?\n---\n", "", markdown, flags=re.S)
    body = LINK_RE.sub(lambda m: m.group(2) or m.group(1).rsplit("/", 1)[-1], body)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def build(meta: dict, sections: list, cast: list[dict], ids: list[str]) -> list[Page]:
    """sections: chapters.Section list (summaries filled). cast: book_reader
    cast dicts (with _notes, _sections); ids: the published id of each."""
    title = meta.get("title") or "Untitled"
    author = meta.get("author") or ""
    readable = [s for s in sections if s.kind != "skip"]
    sec_by_idx = {s.idx: s for s in readable}
    sec_path = {s.idx: chapter_path(s.idx, s.title) for s in readable}
    sec_link = {i: _link(p, sec_by_idx[i].title) for i, p in sec_path.items()}
    who = {cid: c for c, cid in zip(cast, ids)}
    char_link = {cid: _link(character_path(cid), c["name"]) for cid, c in who.items()}
    patterns = _name_patterns(cast, ids)

    # Relationship statements: (a, b) -> [(section idx, sentence)] from both sides.
    edges: dict[tuple[str, str], list[tuple[str, int, str]]] = {}
    loose: dict[str, list[tuple[int, str]]] = {}
    for c, cid in zip(cast, ids):
        for sidx, note in c.get("_notes", []):
            text = _clean(note.get("key_relationships"))
            if not text:
                continue
            others = [oid for oid, pat in patterns.items() if oid != cid and pat.search(text)]
            if not others:
                loose.setdefault(cid, []).append((sidx, text))
            for oid in others:
                edges.setdefault(tuple(sorted((cid, oid))), []).append((cid, sidx, text))

    pages: list[Page] = []

    # --- characters ----------------------------------------------------------
    people_summary = {cid: _first_sentence(c.get("personality_summary") or "") for cid, c in who.items()}
    for c, cid in zip(cast, ids):
        notes = sorted(c.get("_notes", []), key=lambda n: n[0])
        role = "lead" if c.get("_central") else "supporting"
        chapters_in = [i for i in c.get("_sections", []) if i in sec_path]
        lines = [
            _frontmatter({
                "type": "character",
                "id": cid,
                "name": c["name"],
                "aliases": c.get("aliases", []),
                "role": role,
                "book": title,
                "appears_in": [sec_path[i].removesuffix(".md") for i in chapters_in],
            }),
            f"# {c['name']}",
            "",
            _clean(c.get("personality_summary")) or "_No personality notes yet._",
        ]
        if _clean(c.get("speech_style")):
            lines += ["", "## Voice", _clean(c["speech_style"])]

        # What each chapter establishes, in book order.
        headline = _norm(c.get("personality_summary") or "")
        by_sec: dict[int, list[str]] = {}
        for sidx, note in notes:
            facts = _split_facts(note.get("known_backstory"))
            trait = _clean(note.get("personality_summary"))
            if trait and _norm(trait) != headline:
                facts.append(trait)
            by_sec.setdefault(sidx, []).extend(facts)
        story = [(i, _dedupe(f)) for i, f in sorted(by_sec.items()) if i in sec_link]
        story = [(i, f) for i, f in story if f]
        if story:
            lines += ["", "## In the story"]
            for i, facts in story:
                lines += ["", f"### {sec_link[i]}"] + [f"- {f}" for f in facts]

        rel_lines = []
        for (a, b), stmts in sorted(edges.items()):
            if cid not in (a, b):
                continue
            other = b if a == cid else a
            mine = [(si, t) for src, si, t in stmts if src == cid] or [(si, t) for _, si, t in stmts]
            si, text = mine[0]
            rel_lines.append(f"- {char_link[other]}: {text}" + (f" ({sec_link[si]})" if si in sec_link else ""))
        for si, text in _dedupe_pairs(loose.get(cid, [])):
            rel_lines.append(f"- {text}" + (f" ({sec_link[si]})" if si in sec_link else ""))
        if rel_lines:
            lines += ["", "## Relationships"] + rel_lines

        questions = _dedupe([_clean(n.get("unresolved_questions")) for _, n in notes])
        if questions:
            lines += ["", "## Open questions", "Things the book hints at but never states:"] + [f"- {q}" for q in questions[:6]]

        content = "\n".join(lines) + "\n"

        # Prompt: the page itself, then the people it links to.
        linked = [cid2 for cid2 in _linked_characters(content) if cid2 != cid and cid2 in who][:PROMPT_PEOPLE]
        prompt = to_plain(content)
        if len(prompt) > PROMPT_PAGE_CHARS:
            prompt = prompt[:PROMPT_PAGE_CHARS].rsplit("\n", 1)[0] + "\n…"
        if linked:
            prompt += "\n\nPEOPLE IN YOUR LIFE:\n" + "\n".join(
                f"- {who[o]['name']}: {people_summary[o] or 'appears in your story.'}" for o in linked
            )
        pages.append(Page(character_path(cid), "character", c["name"], people_summary[cid], content, prompt))

    # --- relationships -------------------------------------------------------
    for (a, b), stmts in sorted(edges.items()):
        lines = [
            _frontmatter({"type": "relationship", "between": [character_path(a).removesuffix(".md"), character_path(b).removesuffix(".md")], "book": title}),
            f"# {who[a]['name']} and {who[b]['name']}",
            "",
        ]
        for src, si, text in sorted(stmts, key=lambda x: x[1]):
            where = f" ({sec_link[si]})" if si in sec_link else ""
            lines.append(f"- From {char_link[src]}'s side: {text}{where}")
        pages.append(Page(
            f"relationships/{a}--{b}.md", "relationship", f"{who[a]['name']} and {who[b]['name']}",
            _first_sentence(stmts[0][2]), "\n".join(lines) + "\n",
        ))

    # --- chapters ------------------------------------------------------------
    appears: dict[int, list[str]] = {}
    for c, cid in zip(cast, ids):
        for i in c.get("_sections", []):
            appears.setdefault(i, []).append(cid)
    for n, s in enumerate(readable):
        lines = [
            _frontmatter({
                "type": "chapter",
                "index": n + 1,
                "title": s.title,
                "part": s.part or "",
                "kind": s.kind,
                "pages": f"{s.start_page + 1}-{s.end_page}",
                "book": title,
            }),
            f"# {s.title}",
        ]
        if s.part:
            lines += ["", f"_Part of {s.part}_"]
        lines += ["", _clean(s.summary) or "_No summary._"]
        cast_here = appears.get(s.idx, [])
        if cast_here:
            lines += ["", "## Who appears"] + [f"- {char_link[c]}" for c in cast_here]
        nav = []
        if n > 0:
            nav.append(f"Previous: {sec_link[readable[n - 1].idx]}")
        if n + 1 < len(readable):
            nav.append(f"Next: {sec_link[readable[n + 1].idx]}")
        if nav:
            lines += ["", " · ".join(nav)]
        pages.append(Page(sec_path[s.idx], "chapter", s.title, _first_sentence(s.summary), "\n".join(lines) + "\n"))

    # --- timeline + index ----------------------------------------------------
    tl = [_frontmatter({"type": "timeline", "book": title}), f"# Timeline of {title}", ""]
    for n, s in enumerate(readable, start=1):
        tl.append(f"{n}. {sec_link[s.idx]}: {_clean(s.summary) or '…'}")
    pages.append(Page("timeline.md", "timeline", f"Timeline of {title}", f"{len(readable)} chapters", "\n".join(tl) + "\n"))

    leads = [cid for c, cid in zip(cast, ids) if c.get("_central")]
    others = [cid for c, cid in zip(cast, ids) if not c.get("_central")]
    idx = [
        _frontmatter({"type": "book", "title": title, "author": author, "chapters": len(readable), "characters": len(cast)}),
        f"# {title}",
    ]
    if author:
        idx += ["", f"by {author}"]
    idx += ["", "See the [[timeline|timeline]] for what happens, chapter by chapter."]
    if leads:
        idx += ["", "## Leads"] + [f"- {char_link[c]}: {people_summary[c]}" for c in leads]
    if others:
        idx += ["", "## Supporting cast"] + [f"- {char_link[c]}" for c in others]
    idx += ["", "## Chapters"] + [f"{n}. {sec_link[s.idx]}" for n, s in enumerate(readable, start=1)]
    pages.append(Page("index.md", "index", title, f"{len(cast)} characters · {len(readable)} chapters", "\n".join(idx) + "\n"))
    return pages


def _split_facts(text) -> list[str]:
    """'Born in 1933.; Married at 14.' -> two facts (list answers arrive '; '-joined)."""
    t = _clean(text)
    if not t:
        return []
    parts = re.split(r"(?<=[.!?])\s*;\s+|;\s+(?=[A-Z])", t)
    return [p.strip(" ;") for p in parts if p.strip(" ;")]


def _dedupe_pairs(items: list[tuple[int, str]]) -> list[tuple[int, str]]:
    seen, out = set(), []
    for si, t in items:
        k = _norm(t)
        if k not in seen:
            seen.add(k)
            out.append((si, t))
    return out[:6]


def _linked_characters(markdown: str) -> list[str]:
    out = []
    for m in LINK_RE.finditer(markdown):
        target = m.group(1)
        if target.startswith("characters/"):
            cid = target.removeprefix("characters/")
            if cid not in out:
                out.append(cid)
    return out


def export_zip(book_title: str, pages: list[dict]) -> bytes:
    """pages: rows with path + content. One folder per book inside the zip."""
    root = _slug(book_title).replace("_", "-") or "book"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in pages:
            zf.writestr(f"{root}/{p['path']}", p["content"])
    return buf.getvalue()


# --- Prompts rendered at chat time (spoiler limit, smaller budgets) ----------

_CHAPTER_REF = re.compile(r"\[\[chapters/(\d{3})-")


def page_until(content: str, until: int) -> str:
    """The character page as the reader knows it after chapter ``until``:
    chapter sections after it, relationships first stated after it, and the
    open questions (which hint at the whole book) are dropped."""
    out: list[str] = []
    section = ""
    skipping = False
    for line in content.split("\n"):
        if line.startswith("## "):
            section = line.strip()
            skipping = section == "## Open questions"
        elif line.startswith("### "):
            m = _CHAPTER_REF.search(line)
            skipping = bool(m) and int(m.group(1)) > until
        elif section == "## Relationships" and line.startswith("- "):
            refs = [int(x) for x in _CHAPTER_REF.findall(line)]
            if refs and min(refs) > until:
                continue
        if not skipping:
            out.append(line)
    return "\n".join(out)


def render_prompt(content: str, people: dict[str, tuple[str, str]], self_id: str,
                  max_chars: int = PROMPT_PAGE_CHARS, max_people: int = PROMPT_PEOPLE) -> str:
    """Plain-text prompt for a character page. people: id -> (name, one-line summary)."""
    prompt = to_plain(content)
    if len(prompt) > max_chars:
        prompt = prompt[:max_chars].rsplit("\n", 1)[0] + "\n…"
    linked = [c for c in _linked_characters(content) if c != self_id and c in people][:max_people]
    if linked:
        prompt += "\n\nPEOPLE IN YOUR LIFE:\n" + "\n".join(
            f"- {people[c][0]}: {people[c][1] or 'appears in your story.'}" for c in linked
        )
    return prompt


def build_from_profiles(meta: dict, chapters: list[dict], characters: list) -> list[Page]:
    """A wiki for a book read before wikis existed, from what was stored then:
    the chapter list (with summaries) and the final character profiles. No
    LLM calls. Each profile's facts are filed under the chapter the character
    first appears in, since per-chapter notes weren't kept."""
    from types import SimpleNamespace

    sections = [
        SimpleNamespace(idx=c["idx"], title=c["title"], kind=c.get("kind") or "content",
                        part=c.get("part") or "", summary=c.get("summary") or "",
                        start_page=c.get("start_page") or 0, end_page=c.get("end_page") or 0)
        for c in chapters
    ]
    readable = {s.idx for s in sections if s.kind != "skip"}
    cast, ids = [], []
    for ch in characters:
        secs = [i for i in (ch.chapters or []) if i in readable]
        first = secs[0] if secs else (min(readable) if readable else 0)
        cast.append({
            "name": ch.name,
            "aliases": list(ch.aliases or []),
            "personality_summary": ch.personality_summary,
            "speech_style": ch.speech_style,
            "_sections": secs,
            "_central": (ch.role or "") == "lead",
            "_notes": [(first, {
                "known_backstory": ch.known_backstory,
                "key_relationships": ch.key_relationships,
                "unresolved_questions": ch.unresolved_questions,
                "personality_summary": "",
            })],
        })
        ids.append(ch.id)
    return build(meta, sections, cast, ids)
