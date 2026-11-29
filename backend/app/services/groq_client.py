"""
Deprecated: kept so old imports keep working.
All LLM calls now go through ``app.services.llm_client`` (Ollama + Groq fallback).
"""
from app.services.llm_client import chat_completion, chat_completion_ex  # noqa: F401
