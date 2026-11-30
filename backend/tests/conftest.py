"""Tests run on a throwaway SQLite database with fake embeddings and a fake
LLM: no network, no Neon, no model downloads."""
import hashlib
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import settings  # noqa: E402

DIM = settings.EMBEDDING_DIM


def fake_embed(texts):
    """Deterministic bag-of-words vectors: texts sharing words are similar."""
    out = np.zeros((len(texts), DIM), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in str(text).lower().split():
            h = int(hashlib.md5(word.strip(".,!?\"'").encode()).hexdigest(), 16)
            out[row, h % DIM] += 1.0
    return out


@pytest.fixture(autouse=True)
def sqlite_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", "")
    monkeypatch.setattr(settings, "DATABASE_PATH", str(tmp_path / "test.db"))
    from app.services import db, vector_store

    monkeypatch.setattr(vector_store, "embed", fake_embed)
    db.init_db()
    yield db


@pytest.fixture
def user(sqlite_db):
    db = sqlite_db
    uid = db.create_user("reader", "x")
    token = "test-token"
    db.create_session(token, uid, datetime.now(timezone.utc) + timedelta(hours=1))
    return {"id": uid, "token": token}


def make_character(cid, name, chapters, **kw):
    from app.models.schemas import CharacterProfile

    return CharacterProfile(
        id=cid, name=name, aliases=kw.get("aliases", []),
        personality_summary=kw.get("personality", f"{name} is brave."),
        speech_style="Plain.", known_backstory=kw.get("backstory", f"{name} grew up in a village."),
        key_relationships=kw.get("relationships", ""), unresolved_questions="",
        chapters=chapters, role=kw.get("role", "lead"),
    )


@pytest.fixture
def book(sqlite_db, user):
    """A two-hero anthology: Asha in chapter 1, Ravi in chapter 2."""
    from app.services import store, vector_store

    db = sqlite_db
    chars = [
        make_character("asha", "Asha", [1], relationships="Asha trusts Ravi."),
        make_character("ravi", "Ravi", [2]),
    ]
    book_id = store.create_book("Two Heroes", chars, num_chunks=4, user_id=user["id"])
    db.save_chapters(book_id, [
        {"idx": 0, "title": "Contents", "kind": "skip"},
        {"idx": 1, "title": "Asha at the River", "kind": "content", "summary": "Asha holds the bridge."},
        {"idx": 2, "title": "Ravi in the Snow", "kind": "content", "summary": "Ravi climbs the ridge."},
    ])
    vector_store.index_chunks(
        book_id,
        [
            "Asha held the river bridge all night against the raiders.",
            "At dawn Asha saw the bridge was still standing.",
            "Ravi climbed the snow ridge under fire.",
            "Ravi fell on the snow ridge; the bridge story was long over.",
        ],
        chunk_sections=[1, 1, 2, 2],
    )
    return book_id
