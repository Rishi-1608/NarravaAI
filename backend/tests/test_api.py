import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    from app import main

    monkeypatch.setattr(main.settings, "WARM_EMBEDDER_ON_STARTUP", False, raising=False)
    with TestClient(main.app) as c:
        yield c


def _auth(user):
    return {"Authorization": f"Bearer {user['token']}"}


def test_characters_lists_readable_chapters(client, user, book):
    r = client.get(f"/books/{book}/characters", headers=_auth(user))
    assert r.status_code == 200
    assert [c["idx"] for c in r.json()["chapters"]] == [1, 2]


def _events(r):
    return [json.loads(line[5:]) for line in r.text.splitlines() if line.startswith("data:")]


def test_stream_chat_sends_pieces_and_saves_the_exchange(client, user, book, monkeypatch):
    from app.services import persona_chat

    def fake_stream(system_prompt, user_prompt, **kw):
        yield "I held "
        yield "the bridge."

    monkeypatch.setattr(persona_chat, "chat_stream", fake_stream)
    r = client.post(f"/chat/{book}/asha/stream", headers=_auth(user), json={"message": "What did you do?"})
    assert r.status_code == 200
    events = _events(r)
    assert [e.get("delta") for e in events[:-1]] == ["I held ", "the bridge."]
    assert events[-1] == {"done": True}
    history = client.get(f"/chat/{book}/asha/history", headers=_auth(user)).json()
    assert [h["content"] for h in history][-2:] == ["What did you do?", "I held the bridge."]


def test_reading_limit_cuts_context_and_guards_spoilers(client, user, book, monkeypatch):
    from app.services import persona_chat

    calls = []

    def fake_completion(system_prompt, user_prompt, json_mode=False, **kw):
        calls.append(system_prompt)
        if json_mode:  # the spoiler check: flag the first draft only
            return '{"reveals": true, "what": "I fall at the ridge"}' if len(calls) == 2 else '{"reveals": false}'
        return "I fall at the ridge." if len(calls) == 1 else "I held the bridge, and I'll hold it again."

    monkeypatch.setattr(persona_chat, "chat_completion", fake_completion)
    r = client.post(f"/chat/{book}/asha/stream", headers=_auth(user),
                    json={"message": "How does it end?", "until_chapter": 1})
    events = _events(r)
    assert "".join(e.get("delta", "") for e in events) == "I held the bridge, and I'll hold it again."
    first = calls[0]
    assert "SPOILER LIMIT" in first and "Asha at the River" in first
    assert "snow" not in first.lower()                    # chapter 2 passages stay out
    assert "I fall at the ridge" in calls[2]              # the retry is told what not to say


def test_stream_chat_reports_llm_failure(client, user, book, monkeypatch):
    from app.services import persona_chat
    from app.services.llm_client import LLMError

    def failing(*a, **k):
        raise LLMError("all down")
        yield  # pragma: no cover

    monkeypatch.setattr(persona_chat, "chat_stream", failing)
    r = client.post(f"/chat/{book}/asha/stream", headers=_auth(user), json={"message": "hi"})
    assert "didn't answer" in r.text


def test_rebuild_wiki_for_an_old_book(client, user, book):
    r = client.post(f"/books/{book}/wiki/rebuild", headers=_auth(user))
    assert r.status_code == 200, r.text
    assert any(p["path"] == "characters/asha.md" for p in r.json())
    assert client.get(f"/books/{book}/characters", headers=_auth(user)).json()["has_wiki"] is True
    assert client.post(f"/books/{book}/wiki/rebuild", headers=_auth(user)).status_code == 409
    page = client.get(f"/books/{book}/wiki/page", params={"path": "characters/asha"}, headers=_auth(user))
    assert page.status_code == 200 and "Asha" in page.json()["content"]


def test_other_users_cannot_read_the_wiki(client, user, book, sqlite_db):
    from datetime import datetime, timedelta, timezone

    other = sqlite_db.create_user("someone", "x")
    sqlite_db.create_session("other-token", other, datetime.now(timezone.utc) + timedelta(hours=1))
    client.post(f"/books/{book}/wiki/rebuild", headers=_auth(user))
    r = client.get(f"/books/{book}/wiki", headers={"Authorization": "Bearer other-token"})
    assert r.status_code == 404
