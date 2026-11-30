import logging
import sqlite3
import json
import os
from datetime import datetime, timezone
from app.core.config import settings
from app.models.schemas import CharacterProfile

try:
    import psycopg2
    import psycopg2.extras
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False


def is_postgres() -> bool:
    url = settings.DATABASE_URL.strip()
    return bool(url and (url.startswith("postgresql://") or url.startswith("postgres://")))


# --- Postgres connection pool -------------------------------------------------
# Opening a connection to Neon (TCP + TLS + auth) costs 100-300 ms, and a chat
# turn used to open three or four. Connections are now reused: get_db_connection()
# hands out a pooled connection whose close() returns it to the pool, so callers
# keep their usual open / try / finally close pattern.
import threading as _threading
import time as _time

_POOL_MAX_IDLE = 4          # idle connections kept open (Render free tier: keep it small)
_POOL_CHECK_AFTER_S = 30.0  # ping a connection idle this long before reusing it (Neon drops idle ones)
_pool: list = []            # [(raw_conn, last_used_monotonic)]
_pool_lock = _threading.Lock()


class _PooledConnection:
    """Proxy for a psycopg2 connection; close() gives it back to the pool."""

    def __init__(self, raw):
        self._raw = raw
        self._released = False

    def __getattr__(self, name):
        return getattr(self._raw, name)

    def close(self):
        if self._released:
            return
        self._released = True
        raw = self._raw
        try:
            if raw.closed:
                return
            # Never hand out a connection mid-transaction or in an error state.
            raw.rollback()
        except Exception:
            _discard(raw)
            return
        with _pool_lock:
            if len(_pool) < _POOL_MAX_IDLE:
                _pool.append((raw, _time.monotonic()))
                return
        _discard(raw)

    def __del__(self):  # a caller forgot close(): don't leak the connection
        try:
            self.close()
        except Exception:
            pass


def _discard(raw) -> None:
    try:
        raw.close()
    except Exception:
        pass


def _new_pg_connection():
    url = settings.DATABASE_URL.replace("postgres://", "postgresql://")
    conn = psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = False
    return conn


def _alive(raw) -> bool:
    try:
        with raw.cursor() as cur:
            cur.execute("SELECT 1")
        raw.rollback()
        return True
    except Exception:
        return False


def _checkout_pg():
    while True:
        with _pool_lock:
            if not _pool:
                break
            raw, last_used = _pool.pop()
        if raw.closed:
            continue
        if _time.monotonic() - last_used > _POOL_CHECK_AFTER_S and not _alive(raw):
            _discard(raw)
            continue
        return raw
    return _new_pg_connection()


def close_pool() -> None:
    with _pool_lock:
        conns = [c for c, _ in _pool]
        _pool.clear()
    for c in conns:
        _discard(c)


def get_db_connection():
    if is_postgres():
        if not PSYCOPG2_AVAILABLE:
            raise RuntimeError("psycopg2 is required for PostgreSQL connections. Run 'pip install psycopg2-binary'")
        return _PooledConnection(_checkout_pg())
    else:
        db_dir = os.path.dirname(settings.DATABASE_PATH)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(settings.DATABASE_PATH, check_same_thread=False)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.row_factory = sqlite3.Row
        return conn


def _sql(query: str) -> str:
    """Translates parameter placeholders for PostgreSQL (%s) vs SQLite (?)."""
    if is_postgres():
        return query.replace("?", "%s")
    return query


def run_migrations(conn):
    cursor = conn.cursor()
    # 1. Check if group_members has book_id column. If not, drop groups tables to recreate.
    has_group_members_book_id = False
    if is_postgres():
        try:
            cursor.execute("SELECT column_name FROM information_schema.columns WHERE table_name='group_members' AND column_name='book_id'")
            has_group_members_book_id = bool(cursor.fetchone())
        except Exception:
            conn.rollback()
    else:
        try:
            cursor.execute("PRAGMA table_info(group_members)")
            cols = cursor.fetchall()
            has_group_members_book_id = any(c[1] == 'book_id' for c in cols)
        except Exception:
            pass

    table_exists = False
    if is_postgres():
        try:
            cursor.execute("SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'group_members')")
            table_exists = cursor.fetchone().get('exists', False)
        except Exception:
            conn.rollback()
    else:
        try:
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='group_members'")
            table_exists = bool(cursor.fetchone())
        except Exception:
            pass

    if table_exists and not has_group_members_book_id:
        if is_postgres():
            cursor.execute("DROP TABLE IF EXISTS group_chats CASCADE;")
            cursor.execute("DROP TABLE IF EXISTS group_members CASCADE;")
            cursor.execute("DROP TABLE IF EXISTS groups CASCADE;")
        else:
            cursor.execute("DROP TABLE IF EXISTS group_chats;")
            cursor.execute("DROP TABLE IF EXISTS group_members;")
            cursor.execute("DROP TABLE IF EXISTS groups;")
        conn.commit()

    # 2. Check if chats has scenario column.
    chats_has_scenario = False
    if is_postgres():
        try:
            cursor.execute("SELECT column_name FROM information_schema.columns WHERE table_name='chats' AND column_name='scenario'")
            chats_has_scenario = bool(cursor.fetchone())
        except Exception:
            conn.rollback()
    else:
        try:
            cursor.execute("PRAGMA table_info(chats)")
            cols = cursor.fetchall()
            chats_has_scenario = any(c[1] == 'scenario' for c in cols)
        except Exception:
            pass
            
    chats_exists = False
    if is_postgres():
        try:
            cursor.execute("SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'chats')")
            chats_exists = cursor.fetchone().get('exists', False)
        except Exception:
            conn.rollback()
    else:
        try:
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='chats'")
            chats_exists = bool(cursor.fetchone())
        except Exception:
            pass

    if chats_exists and not chats_has_scenario:
        cursor.execute("ALTER TABLE chats ADD COLUMN scenario TEXT;")
        conn.commit()

    # 3. Check if group_chats has scenario column.
    group_chats_has_scenario = False
    if is_postgres():
        try:
            cursor.execute("SELECT column_name FROM information_schema.columns WHERE table_name='group_chats' AND column_name='scenario'")
            group_chats_has_scenario = bool(cursor.fetchone())
        except Exception:
            conn.rollback()
    else:
        try:
            cursor.execute("PRAGMA table_info(group_chats)")
            cols = cursor.fetchall()
            group_chats_has_scenario = any(c[1] == 'scenario' for c in cols)
        except Exception:
            pass
            
    group_chats_exists = False
    if is_postgres():
        try:
            cursor.execute("SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'group_chats')")
            group_chats_exists = cursor.fetchone().get('exists', False)
        except Exception:
            conn.rollback()
    else:
        try:
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='group_chats'")
            group_chats_exists = bool(cursor.fetchone())
        except Exception:
            pass

    # 4. characters.chapter_idxs (chapter-wise ingest)
    try:
        if is_postgres():
            cursor.execute("SELECT column_name FROM information_schema.columns WHERE table_name='characters' AND column_name='chapter_idxs'")
            has_col = bool(cursor.fetchone())
            cursor.execute("SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'characters')")
            chars_exists = cursor.fetchone().get('exists', False)
        else:
            cursor.execute("PRAGMA table_info(characters)")
            cols = cursor.fetchall()
            chars_exists = bool(cols)
            has_col = any(c[1] == 'chapter_idxs' for c in cols)
        if chars_exists and not has_col:
            cursor.execute("ALTER TABLE characters ADD COLUMN chapter_idxs TEXT;")
            conn.commit()
        if is_postgres():
            cursor.execute("SELECT column_name FROM information_schema.columns WHERE table_name='characters' AND column_name='role'")
            has_role = bool(cursor.fetchone())
        else:
            cursor.execute("PRAGMA table_info(characters)")
            has_role = any(c[1] == 'role' for c in cursor.fetchall())
        if chars_exists and not has_role:
            cursor.execute("ALTER TABLE characters ADD COLUMN role TEXT;")
            conn.commit()
    except Exception:
        conn.rollback()

    if group_chats_exists and not group_chats_has_scenario:
        cursor.execute("ALTER TABLE group_chats ADD COLUMN scenario TEXT;")
        conn.commit()


def init_db():
    conn = get_db_connection()
    
    # Run migrations first
    run_migrations(conn)
    
    cursor = conn.cursor()
    
    if is_postgres():
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username VARCHAR(255) NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token VARCHAR(255) PRIMARY KEY,
            user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id VARCHAR(255) PRIMARY KEY,
            user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            num_chunks INT NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS characters (
            book_id VARCHAR(255) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
            id VARCHAR(255) NOT NULL,
            name TEXT NOT NULL,
            aliases TEXT,
            personality_summary TEXT,
            speech_style TEXT,
            known_backstory TEXT,
            key_relationships TEXT,
            unresolved_questions TEXT,
            chapter_idxs TEXT,
            role TEXT,
            PRIMARY KEY (book_id, id)
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id SERIAL PRIMARY KEY,
            user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            book_id VARCHAR(255) NOT NULL,
            character_id VARCHAR(255) NOT NULL,
            role VARCHAR(50) NOT NULL,
            content TEXT NOT NULL,
            scenario TEXT,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (book_id, character_id) REFERENCES characters(book_id, id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS groups (
            id VARCHAR(255) PRIMARY KEY,
            user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            book_id VARCHAR(255) REFERENCES books(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS group_members (
            group_id VARCHAR(255) NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
            book_id VARCHAR(255) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
            character_id VARCHAR(255) NOT NULL,
            PRIMARY KEY (group_id, book_id, character_id),
            FOREIGN KEY (book_id, character_id) REFERENCES characters(book_id, id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS group_chats (
            id SERIAL PRIMARY KEY,
            group_id VARCHAR(255) NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
            role VARCHAR(50) NOT NULL,
            character_id VARCHAR(255),
            character_name TEXT,
            content TEXT NOT NULL,
            scenario TEXT,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chapters (
            book_id VARCHAR(255) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
            idx INT NOT NULL,
            title TEXT NOT NULL,
            part TEXT,
            kind VARCHAR(20) NOT NULL,
            start_page INT,
            end_page INT,
            summary TEXT,
            PRIMARY KEY (book_id, idx)
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS llm_cache (
            key VARCHAR(64) PRIMARY KEY,
            value TEXT NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        """)
        # Passages for semantic search (see vector_store). Needs pgvector,
        # which Neon and Render Postgres both ship.
        try:
            cursor.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        except Exception as exc:
            conn.rollback()
            raise RuntimeError(
                "The pgvector extension is missing on this Postgres server. "
                "Enable it (CREATE EXTENSION vector) or use a host that provides it."
            ) from exc
        cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS book_chunks (
            book_id VARCHAR(255) NOT NULL REFERENCES books(id) ON DELETE CASCADE,
            chunk_index INT NOT NULL,
            section INT,
            content TEXT NOT NULL,
            embedding vector({int(settings.EMBEDDING_DIM)}) NOT NULL,
            PRIMARY KEY (book_id, chunk_index)
        );
        """)
    else:
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            num_chunks INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS characters (
            book_id TEXT NOT NULL,
            id TEXT NOT NULL,
            name TEXT NOT NULL,
            aliases TEXT,
            personality_summary TEXT,
            speech_style TEXT,
            known_backstory TEXT,
            key_relationships TEXT,
            unresolved_questions TEXT,
            chapter_idxs TEXT,
            role TEXT,
            PRIMARY KEY (book_id, id),
            FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            book_id TEXT NOT NULL,
            character_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            scenario TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(book_id, character_id) REFERENCES characters(book_id, id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS groups (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            book_id TEXT,
            name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS group_members (
            group_id TEXT NOT NULL,
            book_id TEXT NOT NULL,
            character_id TEXT NOT NULL,
            PRIMARY KEY (group_id, book_id, character_id),
            FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE,
            FOREIGN KEY(book_id, character_id) REFERENCES characters(book_id, id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS group_chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id TEXT NOT NULL,
            role TEXT NOT NULL,
            character_id TEXT,
            character_name TEXT,
            content TEXT NOT NULL,
            scenario TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(group_id) REFERENCES groups(id) ON DELETE CASCADE
        );
        """)
    
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chapters (
            book_id TEXT NOT NULL,
            idx INTEGER NOT NULL,
            title TEXT NOT NULL,
            part TEXT,
            kind TEXT NOT NULL,
            start_page INTEGER,
            end_page INTEGER,
            summary TEXT,
            PRIMARY KEY (book_id, idx),
            FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS llm_cache (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS book_chunks (
            book_id TEXT NOT NULL,
            chunk_index INTEGER NOT NULL,
            section INTEGER,
            content TEXT NOT NULL,
            embedding BLOB NOT NULL,
            PRIMARY KEY (book_id, chunk_index),
            FOREIGN KEY(book_id) REFERENCES books(id) ON DELETE CASCADE
        );
        """)

    conn.commit()
    _add_late_columns(conn)
    _create_wiki_table(conn)
    _create_extra_tables(conn)
    conn.close()


def _create_wiki_table(conn) -> None:
    """Per-book OKF wiki pages (see okf.py)."""
    cursor = conn.cursor()
    text_key = "VARCHAR(255)" if is_postgres() else "TEXT"
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS wiki_pages (
        book_id {text_key} NOT NULL REFERENCES books(id) ON DELETE CASCADE,
        path {text_key} NOT NULL,
        kind VARCHAR(20) NOT NULL,
        title TEXT NOT NULL,
        summary TEXT,
        content TEXT NOT NULL,
        prompt TEXT,
        PRIMARY KEY (book_id, path)
    );
    """)
    conn.commit()


def _add_late_columns(conn) -> None:
    """Columns added after the first release; existing rows get the default."""
    cursor = conn.cursor()
    if is_postgres():
        # 'reading' while characters are still being found; 'ready' once the whole book is read.
        cursor.execute("ALTER TABLE books ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'ready';")
        # Character mentions are now matched at query time (vector_store), not stored.
        cursor.execute("ALTER TABLE book_chunks DROP COLUMN IF EXISTS mentions;")
    else:
        cursor.execute("PRAGMA table_info(books)")
        if not any(c[1] == "status" for c in cursor.fetchall()):
            cursor.execute("ALTER TABLE books ADD COLUMN status TEXT NOT NULL DEFAULT 'ready'")
        cursor.execute("PRAGMA table_info(book_chunks)")
        if any(c[1] == "mentions" for c in cursor.fetchall()):
            cursor.execute("ALTER TABLE book_chunks DROP COLUMN mentions")
    conn.commit()

# --- Auth Helpers ---

def create_user(username: str, password_hash: str) -> int:
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        if is_postgres():
            cursor.execute(
                "INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING id",
                (username, password_hash)
            )
            user_id = cursor.fetchone()["id"]
        else:
            cursor.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, password_hash)
            )
            user_id = cursor.lastrowid
        conn.commit()
        return user_id
    except (sqlite3.IntegrityError, Exception):
        conn.rollback()
        return None
    finally:
        conn.close()

def get_user_by_username(username: str) -> dict | None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(_sql("SELECT * FROM users WHERE username = ?"), (username,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def create_session(token: str, user_id: int, expires_at: datetime) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)"),
        (token, user_id, expires_at.isoformat())
    )
    conn.commit()
    conn.close()

def get_user_by_session(token: str) -> dict | None:
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    cursor.execute(
        _sql("""
        SELECT users.* FROM users
        JOIN sessions ON users.id = sessions.user_id
        WHERE sessions.token = ? AND sessions.expires_at > ?
        """),
        (token, now)
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def delete_session(token: str) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(_sql("DELETE FROM sessions WHERE token = ?"), (token,))
    conn.commit()
    conn.close()

# --- Book / Characters Helpers ---

def create_book(book_id: str, title: str, num_chunks: int, user_id: int, status: str = "ready") -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("INSERT INTO books (id, title, num_chunks, user_id, status) VALUES (?, ?, ?, ?, ?)"),
        (book_id, title, num_chunks, user_id, status)
    )
    conn.commit()
    conn.close()


def set_book_status(book_id: str, status: str) -> None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("UPDATE books SET status = ? WHERE id = ?"), (status, book_id))
        conn.commit()
    finally:
        conn.close()

def delete_book(book_id: str, user_id: int) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("DELETE FROM books WHERE id = ? AND user_id = ?"),
        (book_id, user_id)
    )
    conn.commit()
    conn.close()
    return True

def save_character(book_id: str, character: CharacterProfile) -> None:
    save_characters(book_id, [character])


_UPSERT_COLUMNS = ("name", "aliases", "personality_summary", "speech_style", "known_backstory",
                   "key_relationships", "unresolved_questions", "chapter_idxs", "role")


def save_characters(book_id: str, characters: list[CharacterProfile]) -> None:
    """Insert or update profiles in one connection. An update keeps the row,
    and so its chats: delete+insert (or SQLite's INSERT OR REPLACE) would
    cascade them away."""
    if not characters:
        return
    sql_query = _sql(
        "INSERT INTO characters (book_id, id, " + ", ".join(_UPSERT_COLUMNS) + ") "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (book_id, id) DO UPDATE SET "
        + ", ".join(f"{c} = excluded.{c}" for c in _UPSERT_COLUMNS)
    )
    rows = [
        (
            book_id, c.id, c.name, json.dumps(c.aliases),
            c.personality_summary, c.speech_style,
            c.known_backstory, c.key_relationships,
            c.unresolved_questions,
            json.dumps(c.chapters or []),
            c.role or "",
        )
        for c in characters
    ]
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if is_postgres():
            import psycopg2.extras
            psycopg2.extras.execute_batch(cursor, sql_query, rows)
        else:
            cursor.executemany(sql_query, rows)
        conn.commit()
    finally:
        conn.close()


def delete_unused_characters(book_id: str, character_ids: list[str]) -> list[str]:
    """Delete these characters unless someone has chatted with them or put
    them in a group. Returns the ids actually deleted."""
    if not character_ids:
        return []
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        deleted = []
        for cid in character_ids:
            cursor.execute(
                _sql("""DELETE FROM characters WHERE book_id = ? AND id = ?
                        AND NOT EXISTS (SELECT 1 FROM chats WHERE book_id = ? AND character_id = ?)
                        AND NOT EXISTS (SELECT 1 FROM group_members WHERE book_id = ? AND character_id = ?)"""),
                (book_id, cid, book_id, cid, book_id, cid),
            )
            if cursor.rowcount:
                deleted.append(cid)
        conn.commit()
        return deleted
    finally:
        conn.close()

def get_book(book_id: str, user_id: int) -> dict | None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(_sql("SELECT * FROM books WHERE id = ? AND user_id = ?"), (book_id, user_id))
    book_row = cursor.fetchone()
    if not book_row:
        conn.close()
        return None
    
    book = dict(book_row)
    
    cursor.execute(_sql("SELECT * FROM characters WHERE book_id = ?"), (book_id,))
    char_rows = cursor.fetchall()
    conn.close()
    
    characters = {}
    for r in char_rows:
        c_dict = dict(r)
        c_dict["aliases"] = json.loads(c_dict["aliases"] or "[]")
        c_dict["chapters"] = json.loads(c_dict.pop("chapter_idxs", None) or "[]")
        c_dict["role"] = c_dict.get("role") or ""
        characters[c_dict["id"]] = CharacterProfile(**c_dict)
        
    book["characters"] = characters
    return book

def get_books_by_user(user_id: int) -> list[dict]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("""SELECT b.*, (SELECT COUNT(*) FROM characters c WHERE c.book_id = b.id) AS num_characters
                FROM books b WHERE b.user_id = ? ORDER BY b.created_at DESC"""),
        (user_id,),
    )
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_character(book_id: str, character_id: str, user_id: int) -> CharacterProfile | None:
    book = get_book(book_id, user_id)
    if not book:
        return None
    return book["characters"].get(character_id)

def get_characters(book_id: str, user_id: int) -> list[CharacterProfile]:
    book = get_book(book_id, user_id)
    if not book:
        return []
    return list(book["characters"].values())

# --- Chat Logs Helpers ---

def append_message(book_id: str, character_id: str, role: str, content: str, user_id: int, scenario: str | None = None) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("""
        INSERT INTO chats (user_id, book_id, character_id, role, content, scenario)
        VALUES (?, ?, ?, ?, ?, ?)
        """),
        (user_id, book_id, character_id, role, content, scenario)
    )
    conn.commit()
    conn.close()

def get_history(book_id: str, character_id: str, user_id: int, limit: int = 10, scenario: str | None = None) -> list[dict]:
    conn = get_db_connection()
    cursor = conn.cursor()
    if scenario:
        cursor.execute(
            _sql("""
            SELECT role, content FROM chats
            WHERE user_id = ? AND book_id = ? AND character_id = ? AND scenario = ?
            ORDER BY id ASC
            """),
            (user_id, book_id, character_id, scenario)
        )
    else:
        cursor.execute(
            _sql("""
            SELECT role, content FROM chats
            WHERE user_id = ? AND book_id = ? AND character_id = ? AND scenario IS NULL
            ORDER BY id ASC
            """),
            (user_id, book_id, character_id)
        )
    rows = cursor.fetchall()
    conn.close()
    history = [dict(r) for r in rows]
    return history[-limit:]

# --- Group Chat Helpers ---

def create_group(group_id: str, book_id: str | None, name: str, characters: list[dict], user_id: int) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            _sql("INSERT INTO groups (id, user_id, book_id, name) VALUES (?, ?, ?, ?)"),
            (group_id, user_id, book_id, name)
        )
        for char in characters:
            bid = char["book_id"]
            cid = char["character_id"]
            cursor.execute(
                _sql("INSERT INTO group_members (group_id, book_id, character_id) VALUES (?, ?, ?)"),
                (group_id, bid, cid)
            )
        conn.commit()
    finally:
        conn.close()

def get_group(group_id: str, user_id: int) -> dict | None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(_sql("SELECT * FROM groups WHERE id = ? AND user_id = ?"), (group_id, user_id))
    group_row = cursor.fetchone()
    if not group_row:
        conn.close()
        return None
    
    group = dict(group_row)
    
    cursor.execute(_sql("SELECT book_id, character_id FROM group_members WHERE group_id = ?"), (group_id,))
    member_rows = cursor.fetchall()
    conn.close()
    
    group["characters"] = [{"book_id": r["book_id"], "character_id": r["character_id"]} for r in member_rows]
    group["character_ids"] = [r["character_id"] for r in member_rows]
    group["group_id"] = group["id"]
    return group

def get_groups_for_book(book_id: str, user_id: int) -> list[dict]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("SELECT * FROM groups WHERE book_id = ? AND user_id = ? ORDER BY created_at DESC"),
        (book_id, user_id)
    )
    rows = cursor.fetchall()
    groups = []
    for r in rows:
        g = dict(r)
        g["group_id"] = g["id"]
        
        cursor2 = conn.cursor()
        cursor2.execute(_sql("SELECT book_id, character_id FROM group_members WHERE group_id = ?"), (g["id"],))
        m_rows = cursor2.fetchall()
        g["characters"] = [{"book_id": mr["book_id"], "character_id": mr["character_id"]} for mr in m_rows]
        g["character_ids"] = [mr["character_id"] for mr in m_rows]
        groups.append(g)
    conn.close()
    return groups

def get_all_groups(user_id: int) -> list[dict]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("SELECT * FROM groups WHERE user_id = ? ORDER BY created_at DESC"),
        (user_id,)
    )
    rows = cursor.fetchall()
    groups = []
    for r in rows:
        g = dict(r)
        g["group_id"] = g["id"]
        
        cursor2 = conn.cursor()
        cursor2.execute(_sql("SELECT book_id, character_id FROM group_members WHERE group_id = ?"), (g["id"],))
        m_rows = cursor2.fetchall()
        g["characters"] = [{"book_id": mr["book_id"], "character_id": mr["character_id"]} for mr in m_rows]
        g["character_ids"] = [mr["character_id"] for mr in m_rows]
        groups.append(g)
    conn.close()
    return groups

def add_group_members(group_id: str, characters: list[dict], user_id: int) -> dict | None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(_sql("SELECT id FROM groups WHERE id = ? AND user_id = ?"), (group_id, user_id))
    if not cursor.fetchone():
        conn.close()
        return None
    
    for char in characters:
        bid = char["book_id"]
        cid = char["character_id"]
        if is_postgres():
            cursor.execute(
                "INSERT INTO group_members (group_id, book_id, character_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (group_id, bid, cid)
            )
        else:
            cursor.execute(
                "INSERT OR IGNORE INTO group_members (group_id, book_id, character_id) VALUES (?, ?, ?)",
                (group_id, bid, cid)
            )
    conn.commit()
    conn.close()
    return get_group(group_id, user_id)

def append_group_message(
    group_id: str,
    role: str,
    content: str,
    character_id: str | None = None,
    character_name: str | None = None,
    scenario: str | None = None,
) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("""
        INSERT INTO group_chats (group_id, role, character_id, character_name, content, scenario)
        VALUES (?, ?, ?, ?, ?, ?)
        """),
        (group_id, role, character_id, character_name, content, scenario)
    )
    conn.commit()
    conn.close()

def get_group_history(group_id: str, user_id: int, limit: int = 30, scenario: str | None = None) -> list[dict]:
    group = get_group(group_id, user_id)
    if not group:
        return []
        
    conn = get_db_connection()
    cursor = conn.cursor()
    if scenario:
        cursor.execute(
            _sql("""
            SELECT role, character_id, character_name, content FROM group_chats
            WHERE group_id = ? AND scenario = ?
            ORDER BY id ASC
            """),
            (group_id, scenario)
        )
    else:
        cursor.execute(
            _sql("""
            SELECT role, character_id, character_name, content FROM group_chats
            WHERE group_id = ? AND scenario IS NULL
            ORDER BY id ASC
            """),
            (group_id,)
        )
    rows = cursor.fetchall()
    conn.close()
    history = [dict(r) for r in rows]
    return history[-limit:]



# --- Chapters ---

def save_chapters(book_id: str, chapters: list[dict]) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(_sql("DELETE FROM chapters WHERE book_id = ?"), (book_id,))
        for c in chapters:
            cursor.execute(
                _sql("""INSERT INTO chapters (book_id, idx, title, part, kind, start_page, end_page, summary)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)"""),
                (book_id, c["idx"], c["title"], c.get("part", ""), c["kind"], c.get("start_page"), c.get("end_page"), c.get("summary", "")),
            )
        conn.commit()
    finally:
        conn.close()


def get_chapters(book_id: str) -> list[dict]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(_sql("SELECT idx, title, part, kind, start_page, end_page, summary FROM chapters WHERE book_id = ? ORDER BY idx"), (book_id,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


# --- LLM result cache (content-addressed; see book_reader) ---

def cache_get(key: str) -> str | None:
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(_sql("SELECT value FROM llm_cache WHERE key = ?"), (key,))
        row = cursor.fetchone()
        conn.close()
        return dict(row)["value"] if row else None
    except Exception:
        return None  # a cache must never break the pipeline


def cache_put(key: str, value: str) -> None:
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        if is_postgres():
            cursor.execute("INSERT INTO llm_cache (key, value) VALUES (%s, %s) ON CONFLICT (key) DO NOTHING", (key, value))
        else:
            cursor.execute("INSERT OR REPLACE INTO llm_cache (key, value) VALUES (?, ?)", (key, value))
        conn.commit()
        conn.close()
    except Exception:
        pass


# --- OKF wiki pages (see okf.py) ---

def save_wiki(book_id: str, pages: list) -> None:
    """Replace a book's wiki with these okf.Page objects, in one transaction."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("DELETE FROM wiki_pages WHERE book_id = ?"), (book_id,))
        rows = [(book_id, p.path, p.kind, p.title, p.summary, p.content, p.prompt or None) for p in pages]
        sql = _sql("INSERT INTO wiki_pages (book_id, path, kind, title, summary, content, prompt) VALUES (?, ?, ?, ?, ?, ?, ?)")
        if is_postgres():
            import psycopg2.extras
            psycopg2.extras.execute_batch(cursor, sql, rows, page_size=200)
        else:
            cursor.executemany(sql, rows)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def list_wiki(book_id: str) -> list[dict]:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("SELECT path, kind, title, summary FROM wiki_pages WHERE book_id = ? ORDER BY path"), (book_id,))
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()


def get_wiki_pages(book_id: str, with_content: bool = True) -> list[dict]:
    cols = "path, kind, title, summary, content" if with_content else "path, kind, title, summary"
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql(f"SELECT {cols} FROM wiki_pages WHERE book_id = ? ORDER BY path"), (book_id,))
        return [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()


def get_wiki_page(book_id: str, path: str) -> dict | None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("SELECT path, kind, title, summary, content, prompt FROM wiki_pages WHERE book_id = ? AND path = ?"), (book_id, path))
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def has_wiki(book_id: str) -> bool:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("SELECT 1 FROM wiki_pages WHERE book_id = ? AND path = 'index.md'"), (book_id,))
        return cursor.fetchone() is not None
    finally:
        conn.close()


# --- Tables added after the first release -----------------------------------

def _create_extra_tables(conn) -> None:
    """Resumable uploads, conversation memory, shared chats, and full-text
    search over passages (Postgres)."""
    cursor = conn.cursor()
    pg = is_postgres()
    key = "VARCHAR(255)" if pg else "TEXT"
    blob = "BYTEA" if pg else "BLOB"
    ts = "TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP" if pg else "TEXT DEFAULT CURRENT_TIMESTAMP"
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS pending_uploads (
        book_id {key} PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,
        user_id INT NOT NULL,
        filename TEXT NOT NULL,
        data {blob} NOT NULL,
        attempts INT NOT NULL DEFAULT 0,
        created_at {ts}
    );
    """)
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS chat_memory (
        book_id {key} NOT NULL REFERENCES books(id) ON DELETE CASCADE,
        character_id {key} NOT NULL,
        user_id INT NOT NULL,
        scenario_key TEXT NOT NULL,
        summary TEXT NOT NULL,
        covered INT NOT NULL,
        PRIMARY KEY (book_id, character_id, user_id, scenario_key)
    );
    """)
    cursor.execute(f"""
    CREATE TABLE IF NOT EXISTS shared_chats (
        id {key} PRIMARY KEY,
        user_id INT NOT NULL,
        book_id {key} NOT NULL REFERENCES books(id) ON DELETE CASCADE,
        character_id {key} NOT NULL,
        book_title TEXT NOT NULL,
        character_name TEXT NOT NULL,
        scenario TEXT,
        messages TEXT NOT NULL,
        created_at {ts}
    );
    """)
    conn.commit()
    if pg:
        # Keyword half of hybrid passage search (see vector_store).
        try:
            cursor.execute("""ALTER TABLE book_chunks ADD COLUMN IF NOT EXISTS tsv tsvector
                              GENERATED ALWAYS AS (to_tsvector('english', content)) STORED""")
            cursor.execute("CREATE INDEX IF NOT EXISTS book_chunks_tsv_idx ON book_chunks USING GIN (tsv)")
            conn.commit()
        except Exception:
            conn.rollback()
            logging.getLogger(__name__).exception("Full-text index on book_chunks not created")


def _scenario_key(scenario: str | None) -> str:
    return scenario or ""


# --- Resumable uploads ---

def save_pending_upload(book_id: str, user_id: int, filename: str, data: bytes) -> None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        blob = psycopg2.Binary(data) if is_postgres() else data
        cursor.execute(_sql("DELETE FROM pending_uploads WHERE book_id = ?"), (book_id,))
        cursor.execute(_sql("INSERT INTO pending_uploads (book_id, user_id, filename, data) VALUES (?, ?, ?, ?)"),
                       (book_id, user_id, filename, blob))
        conn.commit()
    finally:
        conn.close()


def delete_pending_upload(book_id: str) -> None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("DELETE FROM pending_uploads WHERE book_id = ?"), (book_id,))
        conn.commit()
    finally:
        conn.close()


def claim_resumable_uploads(max_attempts: int) -> list[dict]:
    """Books cut off mid-reading (status 'reading') whose file was kept, with
    their attempt count bumped so a book that crashes the reader isn't retried forever."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("""
            SELECT p.book_id, p.user_id, p.filename, p.attempts FROM pending_uploads p
            JOIN books b ON b.id = p.book_id
            WHERE b.status = 'reading' AND p.attempts < ?"""), (max_attempts,))
        rows = [dict(r) for r in cursor.fetchall()]
        for r in rows:
            cursor.execute(_sql("UPDATE pending_uploads SET attempts = attempts + 1 WHERE book_id = ?"), (r["book_id"],))
        conn.commit()
        return rows
    finally:
        conn.close()


def get_pending_upload_data(book_id: str) -> bytes | None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("SELECT data FROM pending_uploads WHERE book_id = ?"), (book_id,))
        row = cursor.fetchone()
        return bytes(dict(row)["data"]) if row else None
    finally:
        conn.close()


def count_books_created_since(user_id: int, since: datetime) -> int:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        value = since if is_postgres() else since.strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(_sql("SELECT COUNT(*) AS n FROM books WHERE user_id = ? AND created_at >= ?"), (user_id, value))
        return int(dict(cursor.fetchone())["n"])
    finally:
        conn.close()


# --- Conversation memory ---

def get_chat_memory(book_id: str, character_id: str, user_id: int, scenario: str | None) -> dict | None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("""SELECT summary, covered FROM chat_memory
                               WHERE book_id = ? AND character_id = ? AND user_id = ? AND scenario_key = ?"""),
                       (book_id, character_id, user_id, _scenario_key(scenario)))
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def save_chat_memory(book_id: str, character_id: str, user_id: int, scenario: str | None, summary: str, covered: int) -> None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("""
            INSERT INTO chat_memory (book_id, character_id, user_id, scenario_key, summary, covered)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (book_id, character_id, user_id, scenario_key)
            DO UPDATE SET summary = excluded.summary, covered = excluded.covered"""),
            (book_id, character_id, user_id, _scenario_key(scenario), summary, covered))
        conn.commit()
    finally:
        conn.close()


# --- Shared chats (public, read-only snapshots) ---

def create_shared_chat(share_id: str, user_id: int, book_id: str, character_id: str, book_title: str,
                       character_name: str, scenario: str | None, messages: list[dict]) -> None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("""INSERT INTO shared_chats
            (id, user_id, book_id, character_id, book_title, character_name, scenario, messages)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)"""),
            (share_id, user_id, book_id, character_id, book_title, character_name, scenario, json.dumps(messages)))
        conn.commit()
    finally:
        conn.close()


def get_shared_chat(share_id: str) -> dict | None:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("""SELECT id, book_title, character_name, character_id, scenario, messages, created_at
                               FROM shared_chats WHERE id = ?"""), (share_id,))
        row = cursor.fetchone()
        if not row:
            return None
        d = dict(row)
        d["messages"] = json.loads(d["messages"])
        d["created_at"] = str(d["created_at"]) if d.get("created_at") else None
        return d
    finally:
        conn.close()


def delete_shared_chat(share_id: str, user_id: int) -> bool:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_sql("DELETE FROM shared_chats WHERE id = ? AND user_id = ?"), (share_id, user_id))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


# --- Sessions housekeeping ---

MAX_SESSIONS_PER_USER = 5


def prune_sessions(user_id: int) -> None:
    """Drop expired sessions, and all but the newest few of this user's."""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        now = datetime.now(timezone.utc).isoformat()
        cursor.execute(_sql("DELETE FROM sessions WHERE expires_at <= ?"), (now,))
        cursor.execute(_sql("SELECT token FROM sessions WHERE user_id = ? ORDER BY expires_at DESC"), (user_id,))
        old = [dict(r)["token"] for r in cursor.fetchall()][MAX_SESSIONS_PER_USER:]
        for t in old:
            cursor.execute(_sql("DELETE FROM sessions WHERE token = ?"), (t,))
        conn.commit()
    finally:
        conn.close()

