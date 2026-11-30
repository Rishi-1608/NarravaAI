"""Rate limits, login lockout, sharing, EPUB reading, conversation memory,
hybrid search and resuming a cut-off upload."""
import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services import limits


@pytest.fixture(autouse=True)
def _fresh_limits():
    limits.reset_all()
    yield
    limits.reset_all()


@pytest.fixture
def client():
    from app import main

    with TestClient(main.app) as c:
        yield c


def _auth(user):
    return {"Authorization": f"Bearer {user['token']}"}


# --- fair use ----------------------------------------------------------------

def test_chat_rate_limit_returns_429_with_retry_after(client, user, book, monkeypatch):
    from app.services import persona_chat

    monkeypatch.setattr(settings, "CHAT_PER_MINUTE", 2)
    monkeypatch.setattr(persona_chat, "chat_completion", lambda *a, **k: "Hello.")
    codes = [client.post(f"/chat/{book}/asha", headers=_auth(user), json={"message": "hi"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    r = client.post(f"/chat/{book}/asha", headers=_auth(user), json={"message": "hi"})
    assert int(r.headers["retry-after"]) > 0 and "Try again in" in r.json()["detail"]


def test_login_locks_after_repeated_wrong_passwords(client, sqlite_db, monkeypatch):
    from app.routers.auth import hash_password

    monkeypatch.setattr(settings, "LOGIN_FAILURES", 3)
    sqlite_db.create_user("asha", hash_password("right-password"))
    bad = [client.post("/auth/login", json={"username": "asha", "password": "nope"}).status_code for _ in range(3)]
    assert bad == [400, 400, 400]
    # Even the right password is refused while locked.
    assert client.post("/auth/login", json={"username": "asha", "password": "right-password"}).status_code == 429


def test_successful_login_clears_failures(client, sqlite_db, monkeypatch):
    from app.routers.auth import hash_password

    monkeypatch.setattr(settings, "LOGIN_FAILURES", 3)
    sqlite_db.create_user("ravi", hash_password("pw-123456"))
    client.post("/auth/login", json={"username": "ravi", "password": "x"})
    assert client.post("/auth/login", json={"username": "ravi", "password": "pw-123456"}).status_code == 200
    for _ in range(2):
        client.post("/auth/login", json={"username": "ravi", "password": "x"})
    assert client.post("/auth/login", json={"username": "ravi", "password": "pw-123456"}).status_code == 200


# --- sharing -------------------------------------------------------------------

def test_share_snapshot_is_public_and_owner_can_remove_it(client, user, book, sqlite_db):
    sqlite_db.append_message(book, "asha", "user", "Who are you?", user_id=user["id"])
    sqlite_db.append_message(book, "asha", "assistant", "The one who held the bridge.", user_id=user["id"])
    r = client.post("/share", headers=_auth(user), json={"book_id": book, "character_id": "asha"})
    assert r.status_code == 200
    sid = r.json()["id"]
    public = client.get(f"/share/{sid}")  # no login
    assert public.status_code == 200
    body = public.json()
    assert body["character_name"] == "Asha" and body["book_title"] == "Two Heroes"
    assert [m["content"] for m in body["messages"]] == ["Who are you?", "The one who held the bridge."]
    assert client.delete(f"/share/{sid}", headers=_auth(user)).status_code == 200
    assert client.get(f"/share/{sid}").status_code == 404


def test_cannot_share_someone_elses_book(client, user, book, sqlite_db):
    from datetime import datetime, timedelta, timezone

    other = sqlite_db.create_user("other", "x")
    sqlite_db.create_session("tok2", other, datetime.now(timezone.utc) + timedelta(hours=1))
    r = client.post("/share", headers={"Authorization": "Bearer tok2"}, json={"book_id": book, "character_id": "asha"})
    assert r.status_code == 404


# --- EPUB ------------------------------------------------------------------------

def _epub() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>""")
        z.writestr("OEBPS/content.opf", """<?xml version="1.0"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Two Heroes</dc:title><dc:creator>A. Writer</dc:creator></metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="c1" href="text/ch1.xhtml" media-type="application/xhtml+xml"/>
    <item id="c2" href="text/ch2.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine><itemref idref="c1"/><itemref idref="c2"/></spine>
</package>""")
        z.writestr("OEBPS/nav.xhtml", """<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body>
<nav epub:type="toc"><ol>
  <li><a href="text/ch1.xhtml">Asha at the River</a></li>
  <li><a href="text/ch2.xhtml#start">Ravi in the Snow</a></li>
</ol></nav></body></html>""")
        z.writestr("OEBPS/text/ch1.xhtml", "<html><body><h1>Asha</h1><p>Asha held the bridge.</p><script>x()</script></body></html>")
        z.writestr("OEBPS/text/ch2.xhtml", "<html><body><p>Ravi climbed the ridge &amp; waited.</p></body></html>")
    return buf.getvalue()


def test_epub_reads_text_toc_and_metadata():
    from app.services import epub_parser

    data = _epub()
    assert epub_parser.looks_like_epub(data)
    pages = epub_parser.read_pages(data)
    assert "Asha held the bridge." in pages[0] and "x()" not in pages[0]
    assert "Ravi climbed the ridge & waited." in pages[1]
    assert epub_parser.read_outline(data) == [
        {"depth": 0, "title": "Asha at the River", "page": 0},
        {"depth": 0, "title": "Ravi in the Snow", "page": 1},
    ]
    assert epub_parser.read_metadata(data) == {"title": "Two Heroes", "author": "A. Writer"}


def test_epub_rejects_non_zip():
    from app.services import epub_parser

    with pytest.raises(ValueError):
        epub_parser.read_pages(b"not a zip at all")


# --- conversation memory -----------------------------------------------------------

def test_memory_folds_old_messages_and_reaches_the_prompt(sqlite_db, user, book, monkeypatch):
    from app.services import memory, persona_chat, store

    db = sqlite_db
    for i in range(30):
        db.append_message(book, "asha", "user" if i % 2 == 0 else "assistant", f"message {i}", user_id=user["id"])
    seen = {}

    def fake_llm(system, user_prompt, **kw):
        seen["prompt"] = system
        return "The reader is called Meena and loves rivers."

    monkeypatch.setattr(memory, "chat_completion", fake_llm)

    class Inline:  # run the background work inline
        def __init__(self, target, **kw):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(memory.threading, "Thread", Inline)
    asha = store.get_character(book, "asha", user_id=user["id"])
    memory.maybe_update(book, asha, user["id"], None)
    assert "message 0" in seen["prompt"] and "message 19" in seen["prompt"]
    assert "message 20" not in seen["prompt"]               # the recent window stays verbatim
    assert db.get_chat_memory(book, "asha", user["id"], None)["covered"] == 20

    system, _, _ = persona_chat._prepare(book, asha, "Do you remember me?", user["id"], None, None)
    assert "Meena and loves rivers" in system


# --- hybrid search -------------------------------------------------------------------

def test_keywords_and_fusion():
    from app.services.vector_store import _fuse, _keywords

    assert _keywords("What did you do at the Badgam airfield in 1947?") == ["badgam", "airfield", "1947"]
    assert _fuse(["a", "b", "c"], ["c", "d"])[0] == "c"     # ranked by both beats ranked by one


def test_keyword_match_finds_exact_names(book):
    from app.services import vector_store

    found = vector_store.query_for_character(book, ["Ravi"], "ridge", top_k=1, sections=[2])
    assert "ridge" in found[0].lower()


# --- resuming a cut-off upload ----------------------------------------------------------

def test_pending_upload_is_claimed_for_resume_with_attempts(sqlite_db, user, book):
    db = sqlite_db
    db.set_book_status(book, "reading")
    db.save_pending_upload(book, user["id"], "two.pdf", b"%PDF-1.4 fake")
    rows = db.claim_resumable_uploads(max_attempts=2)
    assert [r["book_id"] for r in rows] == [book]
    assert db.get_pending_upload_data(book) == b"%PDF-1.4 fake"
    db.claim_resumable_uploads(max_attempts=2)
    assert db.claim_resumable_uploads(max_attempts=2) == []   # gives up after the attempts
    db.delete_pending_upload(book)
    assert db.get_pending_upload_data(book) is None


def test_resumed_cast_keeps_existing_ids(sqlite_db, user, book):
    from app.services.ingest import CastPublisher

    pub = CastPublisher(book, author="")
    pub.seed(sqlite_db.get_characters(book, user_id=user["id"]))
    cast = [{"id": "asha_new", "name": "Asha", "aliases": [], "_keys": {"asha"}, "personality_summary": "",
             "speech_style": "", "known_backstory": "", "key_relationships": "", "unresolved_questions": "",
             "_sections": [1], "_central": True}]
    assert pub._id_for(cast[0], set()) == "asha"
