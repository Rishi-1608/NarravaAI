"""
TEMPORARY in-memory storage.

This holds book metadata, character profiles, and chat history in plain
Python dicts so we can build and test the API/Swagger flow before wiring
up Postgres. Everything here is lost on server restart.

Swap-out plan: once the DB is ready, replace the functions below with
real queries — the function signatures are written so routers don't need
to change, only this file does.
"""
import uuid
from datetime import datetime, timezone

from app.models.schemas import CharacterProfile

# book_id -> {"title": str, "characters": {char_id: CharacterProfile}, "num_chunks": int}
_books: dict[str, dict] = {}

# (book_id, character_id) -> list[{"role": "user"|"assistant", "content": str}]
_chat_history: dict[tuple[str, str], list[dict]] = {}


def create_book(title: str, characters: list[CharacterProfile], num_chunks: int) -> str:
    book_id = uuid.uuid4().hex[:12]
    _books[book_id] = {
        "title": title or "Untitled",
        "characters": {c.id: c for c in characters},
        "num_chunks": num_chunks,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return book_id


def get_book(book_id: str) -> dict | None:
    return _books.get(book_id)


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
    _chat_history.setdefault(key, []).append({"role": role, "content": content})


def get_history(book_id: str, character_id: str, limit: int = 10) -> list[dict]:
    key = (book_id, character_id)
    return _chat_history.get(key, [])[-limit:]
