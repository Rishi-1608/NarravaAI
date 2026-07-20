"""
Centralized app configuration. Values are read from environment variables
(or a local .env file during development).
"""
import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- Groq ---
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # --- Embeddings / retrieval ---
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    CHUNK_SIZE_CHARS: int = 1500
    CHUNK_OVERLAP_CHARS: int = 200
    RETRIEVAL_TOP_K: int = 6

    # --- Storage paths ---
    CHROMA_PERSIST_DIR: str = "./data/chroma"
    UPLOAD_DIR: str = "./data/uploads"

    # --- Misc ---
    MAX_CHARACTERS_TO_EXTRACT: int = 8

    # Origins allowed in local dev by default (Vite dev server).
    # Anything in the EXTRA_ALLOWED_ORIGINS env var (comma-separated) is
    # appended on top of these — that's where you put your deployed
    # frontend's URL (e.g. Vercel) without touching code.
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:5173",  # Vite dev server default
        "http://127.0.0.1:5173",
    ]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        extra = os.getenv("EXTRA_ALLOWED_ORIGINS", "")
        extra_list = [o.strip() for o in extra.split(",") if o.strip()]
        return self.ALLOWED_ORIGINS + extra_list


settings = Settings()