"""
SQLite-backed storage service.
Replaces the temporary in-memory storage with real SQL queries,
preserving memory constraints by evicting oldest books from SQLite
and vector store when MAX_BOOKS_IN_MEMORY is exceeded.
"""
import logging
import uuid
from datetime import datetime, timezone

from app.core.config import settings
from app.models.schemas import CharacterProfile
from app.services import db

logger = logging.getLogger(__name__)


def create_book(title: str, characters: list[CharacterProfile], num_chunks: int, user_id: int) -> str:
    # 1. Enforce MAX_BOOKS_IN_MEMORY limit per user
    user_books = db.get_books_by_user(user_id)
    while len(user_books) >= settings.MAX_BOOKS_IN_MEMORY:
        oldest_book = user_books.pop()  # get_books_by_user returns sorted by created_at DESC, so pop gets oldest
        oldest_id = oldest_book["id"]
        
        # Delete from DB (foreign keys ON DELETE CASCADE handle chats, groups, etc.)
        conn = db.get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM books WHERE id = ?", (oldest_id,))
        conn.commit()
        conn.close()

        # Try to delete the Chroma collection too (best-effort)
        try:
            from app.services.vector_store import delete_collection
            delete_collection(oldest_id)
        except Exception as exc:
            logger.debug("Failed to delete Chroma collection for %s: %s", oldest_id, exc)

        logger.info(
            "Evicted book '%s' (%s) to stay within %d-book limit",
            oldest_book.get("title", "?"), oldest_id, settings.MAX_BOOKS_IN_MEMORY,
        )

    # 2. Create the new book
    book_id = uuid.uuid4().hex[:12]
    db.create_book(book_id, title or "Untitled", num_chunks, user_id)
    
    # 3. Store characters
    for c in characters:
        db.save_character(book_id, c)
        
    return book_id


def get_book(book_id: str, user_id: int) -> dict | None:
    return db.get_book(book_id, user_id)


def delete_book(book_id: str, user_id: int) -> bool:
    book = db.get_book(book_id, user_id)
    if not book:
        return False

    db.delete_book(book_id, user_id)

    try:
        from app.services.vector_store import delete_collection
        delete_collection(book_id)
    except Exception as exc:
        logger.debug("Failed to delete Chroma collection for %s: %s", book_id, exc)

    return True


def get_character(book_id: str, character_id: str, user_id: int) -> CharacterProfile | None:
    return db.get_character(book_id, character_id, user_id)


def get_characters(book_id: str, user_id: int) -> list[CharacterProfile]:
    return db.get_characters(book_id, user_id)


def append_message(book_id: str, character_id: str, role: str, content: str, user_id: int, scenario: str | None = None) -> None:
    db.append_message(book_id, character_id, role, content, user_id, scenario)


def get_history(book_id: str, character_id: str, user_id: int, limit: int = 10, scenario: str | None = None) -> list[dict]:
    return db.get_history(book_id, character_id, user_id, limit, scenario)


# ---------------------------------------------------------------------------
# Group chat
# ---------------------------------------------------------------------------

def create_group(book_id: str | None, name: str, characters: list[dict], user_id: int) -> str:
    group_id = uuid.uuid4().hex[:12]
    db.create_group(group_id, book_id, name, characters, user_id)
    return group_id


def get_group(group_id: str, user_id: int) -> dict | None:
    return db.get_group(group_id, user_id)


def get_groups_for_book(book_id: str, user_id: int) -> list[dict]:
    return db.get_groups_for_book(book_id, user_id)


def get_all_groups(user_id: int) -> list[dict]:
    return db.get_all_groups(user_id)


def add_group_members(group_id: str, characters: list[dict], user_id: int) -> dict | None:
    return db.add_group_members(group_id, characters, user_id)


def append_group_message(
    group_id: str,
    role: str,
    content: str,
    character_id: str | None = None,
    character_name: str | None = None,
    scenario: str | None = None,
) -> None:
    db.append_group_message(group_id, role, content, character_id, character_name, scenario)


def get_group_history(group_id: str, user_id: int, limit: int = 30, scenario: str | None = None) -> list[dict]:
    return db.get_group_history(group_id, user_id, limit, scenario)
