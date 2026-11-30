import pytest

from app.core.config import settings
from app.services import llm_client as L


def test_unconfigured_provider_is_skipped(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDERS", "groq,openai")
    monkeypatch.setattr(settings, "LLM_PROVIDERS_CHAT", "")
    monkeypatch.setattr(settings, "OPENAI_COMPAT_API_KEY", "")
    assert L._provider_order("chat") == ["groq"]
    monkeypatch.setattr(settings, "OPENAI_COMPAT_API_KEY", "k")
    assert L._provider_order("chat") == ["groq", "openai"]


def test_retired_model_falls_back_to_default(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile")
    default = type(settings).model_fields["GROQ_MODEL"].default
    assert L._groq_candidates("chat") == ["llama-3.3-70b-versatile", default]


def test_stream_falls_back_until_first_piece(monkeypatch):
    def broken(*a, **k):
        raise ConnectionError("down")
        yield  # pragma: no cover

    def works(*a, **k):
        yield "Hel"
        yield "lo"

    monkeypatch.setattr(settings, "LLM_PROVIDERS", "groq,ollama")
    monkeypatch.setattr(settings, "LLM_PROVIDERS_CHAT", "")
    monkeypatch.setitem(L._STREAMERS, "groq", broken)
    monkeypatch.setitem(L._STREAMERS, "ollama", works)
    assert "".join(L.chat_stream("s", "u", task="chat")) == "Hello"


def test_stream_raises_when_everyone_fails(monkeypatch):
    def broken(*a, **k):
        raise ConnectionError("down")
        yield  # pragma: no cover

    monkeypatch.setattr(settings, "LLM_PROVIDERS", "groq")
    monkeypatch.setattr(settings, "LLM_PROVIDERS_CHAT", "")
    monkeypatch.setitem(L._STREAMERS, "groq", broken)
    with pytest.raises(L.LLMError):
        list(L.chat_stream("s", "u", task="chat"))
