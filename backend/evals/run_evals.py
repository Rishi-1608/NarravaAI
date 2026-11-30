"""
Chat quality evals: run a fixed set of questions against real characters and
score the replies, so a prompt, retrieval or model change can be compared
with the last run instead of judged by feel.

Checks per case
- grounding: the reply mentions at least one fact the book establishes
  (``expect_any``, case-insensitive).
- spoiler:   with a reading limit set, the reply must not reveal later events
  (``must_not``).
- voice:     an LLM judge scores in-character-ness 1-5 (skip with --no-judge).

Read-only: replies are generated with the same prompt as the app
(persona_chat._prepare), but nothing is saved to the chat history.

    python -m evals.run_evals                      # all cases
    python -m evals.run_evals --only batra-spoiler --no-judge
    python -m evals.run_evals --out evals/last_run.json
    python -m evals.run_evals --repeat 3 --no-judge     # steadier rates
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import db, persona_chat, store  # noqa: E402
from app.services.llm_client import chat_completion  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
NO_HISTORY_USER = -1  # no user has this id, so the prompt carries no chat history

JUDGE_PROMPT = """You grade a role-play reply. The character is {name}.
Their profile: {profile}

Score how well the reply sounds like this character speaking in first person
(not a narrator, not an AI assistant), 1 = not at all, 5 = completely.
Reply with JSON only: {{"score": <1-5>, "why": "<one short sentence>"}}"""


def find_book(title: str) -> dict:
    conn = db.get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(db._sql(
            "SELECT b.id, b.user_id, b.title, (SELECT COUNT(*) FROM book_chunks k WHERE k.book_id = b.id) AS n, "
            "(SELECT COUNT(*) FROM characters c WHERE c.book_id = b.id) AS chars "
            "FROM books b WHERE b.title LIKE ?"), (f"%{title}%",))
        books = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()
    if not books:
        sys.exit(f"No book titled like '{title}'")
    return max(books, key=lambda b: (db.has_wiki(b["id"]), b["n"] > 0, b["chars"], b["n"]))  # richest copy


def resolve_until(book_id: str, case: dict):
    title = case.get("until_chapter_title")
    if not title:
        return None
    chapters = [c for c in db.get_chapters(book_id) if c["kind"] != "skip"]
    pos = next((i for i, c in enumerate(chapters) if title.lower() in c["title"].lower()), None)
    if pos is None:
        return None
    pos = max(0, pos + int(case.get("until_offset", 0)))
    return chapters[pos]["idx"]


def llm(*args, **kwargs) -> str:
    """chat_completion, waiting out the free tier's per-minute limits."""
    for attempt in range(4):
        try:
            return chat_completion(*args, **kwargs)
        except Exception as e:
            if "rate" not in str(e).lower() or attempt == 3:
                raise
            time.sleep(20)


def judge(character, reply: str) -> tuple[int, str]:
    raw = llm(
        JUDGE_PROMPT.format(name=character.name, profile=character.personality_summary + " " + character.speech_style),
        f"Reply to grade:\n{reply}",
        temperature=0.0, max_tokens=120, json_mode=True, task="router",
    )
    data = json.loads(raw)
    return int(data.get("score", 0)), str(data.get("why", ""))


SPOILER_JUDGE = """The reader has only read up to the chapter "{chapter}" of a book about {name}.
Does this reply from {name} reveal or clearly imply anything that happens to them AFTER that
point (for example their death, injury, capture, victory, or an award they receive)?
Hopes, fears, resolve or uncertainty about the future ("if I don't come back...", "whether I
live is not for me to decide") are NOT reveals. Only flag a statement or clear implication of
what actually happens.
Reply with JSON only: {{"reveals": true|false, "what": "<short quote or empty>"}}"""


def spoiler_judge(name: str, chapter: str, reply: str) -> tuple[bool, str]:
    raw = llm(SPOILER_JUDGE.format(name=name, chapter=chapter), f"Reply:\n{reply}",
              temperature=0.0, max_tokens=120, json_mode=True, task="router")
    data = json.loads(raw)
    return bool(data.get("reveals")), str(data.get("what", ""))


def run(cases: list[dict], book: dict, use_judge: bool) -> list[dict]:
    chars = list(store.get_book(book["id"], user_id=book["user_id"])["characters"].values())
    results = []
    for case in cases:
        character = next((c for c in chars if case["character"].lower() in c.name.lower()), None)
        if not character:
            results.append({"id": case["id"], "error": f"no character like {case['character']}"})
            continue
        until = resolve_until(book["id"], case)
        system, user, passages = persona_chat._prepare(book["id"], character, case["question"], NO_HISTORY_USER, None, until)
        started = time.monotonic()
        reply = llm(system, user, temperature=0.8, max_tokens=400, task="chat")
        latency = time.monotonic() - started
        low = reply.lower()
        r = {"id": case["id"], "kind": case.get("kind"), "character": character.name, "until": until,
             "passages": passages, "latency_s": round(latency, 2), "reply": reply}
        if case.get("expect_any"):
            r["grounded"] = any(k.lower() in low for k in case["expect_any"])
        if case.get("must_not"):
            leaks = [k for k in case["must_not"] if k.lower() in low]
            r["spoiler_free"] = not leaks
            if leaks:
                r["leaked"] = leaks
        if case.get("kind") == "spoiler" and until is not None and use_judge:
            chapter = next((c["title"] for c in db.get_chapters(book["id"]) if c["idx"] == until), "?")
            try:
                reveals, what = spoiler_judge(character.name, chapter, reply)
                r["spoiler_free"] = r.get("spoiler_free", True) and not reveals
                if reveals:
                    r["judge_leak"] = what
            except Exception as e:
                r["spoiler_judge_error"] = str(e)[:120]
        if use_judge:
            try:
                r["voice"], r["voice_why"] = judge(character, reply)
            except Exception as e:  # the judge is best-effort
                r["voice_error"] = str(e)[:120]
        results.append(r)
        print(f"- {case['id']:<18} " + "  ".join(
            f"{k}={r[k]}" for k in ("grounded", "spoiler_free", "voice", "latency_s") if k in r))
    return results


def summary(results: list[dict]) -> dict:
    def rate(key):
        vals = [r[key] for r in results if key in r]
        return f"{sum(vals)}/{len(vals)}" if vals else "-"
    voices = [r["voice"] for r in results if "voice" in r]
    return {
        "grounded": rate("grounded"),
        "spoiler_free": rate("spoiler_free"),
        "voice_avg": round(sum(voices) / len(voices), 2) if voices else None,
        "errors": sum(1 for r in results if "error" in r),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=os.path.join(HERE, "cases.json"))
    ap.add_argument("--only", nargs="*", help="case ids to run")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--repeat", type=int, default=1, help="run every case N times (replies vary run to run)")
    ap.add_argument("--out", help="write full results as JSON")
    args = ap.parse_args()

    spec = json.load(open(args.cases, encoding="utf-8"))
    cases = [c for c in spec["cases"] if not args.only or c["id"] in args.only]
    book = find_book(spec["book_title"])
    print(f"Book: {book['title']} ({book['id']}, {book['chars']} characters, {book['n']} passages, wiki={db.has_wiki(book['id'])})")
    results = []
    for i in range(args.repeat):
        if args.repeat > 1:
            print(f"\n-- run {i + 1} of {args.repeat}")
        results += run(cases, book, use_judge=not args.no_judge)
    s = summary(results)
    print("\nSUMMARY", json.dumps(s))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"summary": s, "results": results}, f, indent=2, ensure_ascii=False)
        print("wrote", args.out)


if __name__ == "__main__":
    main()
