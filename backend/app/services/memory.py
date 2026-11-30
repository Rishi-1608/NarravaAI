"""
Long conversations: the persona prompt carries only the last few messages, so
older ones are folded into a running summary that the character "remembers".

After a reply, if enough messages have piled up beyond what the prompt shows,
the overflow (plus the previous summary) is condensed by a cheap LLM call in a
background thread. The summary is per user, character and what-if scenario.
"""
from __future__ import annotations

import logging
import threading

from app.services import db, store
from app.services.llm_client import chat_completion

logger = logging.getLogger(__name__)

RECENT = 10          # messages the persona prompt shows verbatim
SUMMARIZE_EVERY = 12  # fold once this many messages sit outside the recent window, unsummarized
MAX_SUMMARY_TOKENS = 260

_running: set[tuple] = set()
_lock = threading.Lock()

PROMPT = """You keep the memory of a long role-play conversation between a reader ("User") and {name}, \
a character from a book. Update the memory with the new messages below.

Keep what {name} would remember: what the user told them about themselves, questions already \
answered and the answers given, promises, running jokes, the mood between them. Drop small talk. \
Write in the third person, plain prose, at most 150 words.

CURRENT MEMORY:
{summary}

NEW MESSAGES:
{messages}"""


def block(book_id: str, character_id: str, user_id: int, scenario: str | None) -> str:
    """The memory section for the persona prompt ('' when there is none)."""
    try:
        row = db.get_chat_memory(book_id, character_id, user_id, scenario)
    except Exception:
        return ""
    if not row or not row.get("summary"):
        return ""
    return "WHAT YOU REMEMBER FROM EARLIER IN THIS CONVERSATION:\n" + row["summary"]


def maybe_update(book_id: str, character, user_id: int, scenario: str | None) -> None:
    """Fold older messages into the summary if enough have piled up. Runs the
    LLM call on a background thread; at most one per conversation at a time."""
    key = (book_id, character.id, user_id, scenario or "")
    with _lock:
        if key in _running:
            return
        _running.add(key)

    def work():
        try:
            history = store.get_history(book_id, character.id, user_id=user_id, limit=100000, scenario=scenario)
            row = db.get_chat_memory(book_id, character.id, user_id, scenario) or {}
            covered = int(row.get("covered") or 0)
            upto = len(history) - RECENT
            if upto - covered < SUMMARIZE_EVERY:
                return
            new = history[covered:upto]
            lines = "\n".join(f"{'User' if h['role'] == 'user' else character.name}: {h['content']}" for h in new)
            summary = chat_completion(
                PROMPT.format(name=character.name, summary=row.get("summary") or "(nothing yet)", messages=lines),
                "Write the updated memory.",
                temperature=0.2, max_tokens=MAX_SUMMARY_TOKENS, task="router",
            ).strip()
            if summary:
                db.save_chat_memory(book_id, character.id, user_id, scenario, summary, upto)
        except Exception as exc:  # memory is best-effort; chat works without it
            logger.warning("Conversation memory update failed: %s", exc)
        finally:
            with _lock:
                _running.discard(key)

    threading.Thread(target=work, name="chat-memory", daemon=True).start()
