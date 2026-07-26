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


def get_db_connection():
    if is_postgres():
        if not PSYCOPG2_AVAILABLE:
            raise RuntimeError("psycopg2 is required for PostgreSQL connections. Run 'pip install psycopg2-binary'")
        # Handle sslmode or postgres URL prefixes
        url = settings.DATABASE_URL.replace("postgres://", "postgresql://")
        conn = psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)
        conn.autocommit = False
        return conn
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
    
    conn.commit()
    conn.close()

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

def create_book(book_id: str, title: str, num_chunks: int, user_id: int) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        _sql("INSERT INTO books (id, title, num_chunks, user_id) VALUES (?, ?, ?, ?)"),
        (book_id, title, num_chunks, user_id)
    )
    conn.commit()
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
    conn = get_db_connection()
    cursor = conn.cursor()
    aliases_json = json.dumps(character.aliases)
    
    if is_postgres():
        sql_query = """
        INSERT INTO characters 
        (book_id, id, name, aliases, personality_summary, speech_style, known_backstory, key_relationships, unresolved_questions)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (book_id, id) DO UPDATE SET
            name = EXCLUDED.name,
            aliases = EXCLUDED.aliases,
            personality_summary = EXCLUDED.personality_summary,
            speech_style = EXCLUDED.speech_style,
            known_backstory = EXCLUDED.known_backstory,
            key_relationships = EXCLUDED.key_relationships,
            unresolved_questions = EXCLUDED.unresolved_questions
        """
    else:
        sql_query = """
        INSERT OR REPLACE INTO characters 
        (book_id, id, name, aliases, personality_summary, speech_style, known_backstory, key_relationships, unresolved_questions)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

    cursor.execute(
        sql_query,
        (
            book_id, character.id, character.name, aliases_json,
            character.personality_summary, character.speech_style,
            character.known_backstory, character.key_relationships,
            character.unresolved_questions
        )
    )
    conn.commit()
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
        characters[c_dict["id"]] = CharacterProfile(**c_dict)
        
    book["characters"] = characters
    return book

def get_books_by_user(user_id: int) -> list[dict]:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(_sql("SELECT * FROM books WHERE user_id = ? ORDER BY created_at DESC"), (user_id,))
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
            ORDER BY created_at ASC
            """),
            (user_id, book_id, character_id, scenario)
        )
    else:
        cursor.execute(
            _sql("""
            SELECT role, content FROM chats
            WHERE user_id = ? AND book_id = ? AND character_id = ? AND scenario IS NULL
            ORDER BY created_at ASC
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
            ORDER BY created_at ASC
            """),
            (group_id, scenario)
        )
    else:
        cursor.execute(
            _sql("""
            SELECT role, character_id, character_name, content FROM group_chats
            WHERE group_id = ? AND scenario IS NULL
            ORDER BY created_at ASC
            """),
            (group_id,)
        )
    rows = cursor.fetchall()
    conn.close()
    history = [dict(r) for r in rows]
    return history[-limit:]

