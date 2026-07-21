"""
TEMPORARY in-memory storage — now with bounded capacity.

Holds book metadata, character profiles, and chat history in plain
Python dicts.  Everything is lost on server restart.

**Memory guardrails (new)**:
- Books are capped at ``MAX_BOOKS_IN_MEMORY`` — when the limit is hit
  the oldest book (and its Chroma collection) is evicted automatically.
- Chat history per character is capped at
  ``MAX_CHAT_MESSAGES_PER_CHARACTER`` (ring-buffer style).

Swap-out plan: once the DB is ready, replace the functions below with
real queries — the function signatures are written so routers don't need
to change, only this file does.
"""
import logging
import uuid
from collections import OrderedDict
from datetime import datetime, timezone

from app.core.config import settings
from app.models.schemas import CharacterProfile

logger = logging.getLogger(__name__)

# book_id -> {"title": str, "characters": {char_id: CharacterProfile}, "num_chunks": int}
# OrderedDict so we can do LRU eviction (oldest-first).
_books: OrderedDict[str, dict] = OrderedDict()

# (book_id, character_id) -> list[{"role": "user"|"assistant", "content": str}]
_chat_history: dict[tuple[str, str], list[dict]] = {}


def _evict_oldest_book() -> None:
    """Remove the oldest book entry (and its chat history) to free memory."""
    if not _books:
        return
    oldest_id, oldest = _books.popitem(last=False)
    # Clean up associated chat history
    keys_to_drop = [k for k in _chat_history if k[0] == oldest_id]
    for k in keys_to_drop:
        del _chat_history[k]

    # Try to delete the Chroma collection too (best-effort)
    try:
        from app.services.vector_store import delete_collection
        delete_collection(oldest_id)
    except Exception:
        pass  # non-critical

    logger.info(
        "Evicted book '%s' (%s) to stay within %d-book limit",
        oldest.get("title", "?"), oldest_id, settings.MAX_BOOKS_IN_MEMORY,
    )


def create_book(title: str, characters: list[CharacterProfile], num_chunks: int) -> str:
    # Evict if at capacity
    while len(_books) >= settings.MAX_BOOKS_IN_MEMORY:
        _evict_oldest_book()

    book_id = uuid.uuid4().hex[:12]
    _books[book_id] = {
        "title": title or "Untitled",
        "characters": {c.id: c for c in characters},
        "num_chunks": num_chunks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    # Move to end so it's the "newest"
    _books.move_to_end(book_id)
    return book_id


def get_book(book_id: str) -> dict | None:
    book = _books.get(book_id)
    if book:
        # Touch for LRU: mark as most-recently-used
        _books.move_to_end(book_id)
    return book


def get_character(book_id: str, character_id: str) -> CharacterProfile | None:
    book = get_book(book_id)
    if not book:
        return None
    return book["characters"].get(character_id)


def get_characters(book_id: str) -> list[CharacterProfile]:
    book = get_book(book_id)
    if not book:
        return []
    return list(book["characters"].values())


def append_message(book_id: str, character_id: str, role: str, content: str) -> None:
    key = (book_id, character_id)
    history = _chat_history.setdefault(key, [])
    history.append({"role": role, "content": content})
    # Ring-buffer: keep only the most recent N messages
    max_msgs = settings.MAX_CHAT_MESSAGES_PER_CHARACTER
    if len(history) > max_msgs:
        _chat_history[key] = history[-max_msgs:]


def get_history(book_id: str, character_id: str, limit: int = 10) -> list[dict]:
    key = (book_id, character_id)
    return _chat_history.get(key, [])[-limit:]
