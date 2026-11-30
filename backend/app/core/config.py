"""
Centralized app configuration. Values are read from environment variables
(or a local .env file during development).
"""
import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- Groq ---
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "qwen/qwen3.8-27b"          # fast; used for chat (llama-3.3-70b was retired)
    GROQ_MODEL_EXTRACTION: str = "openai/gpt-oss-120b"  # bigger model for one-off character extraction; "" = GROQ_MODEL
    # Bulk reading (chapter-wise extraction) rotates across models: each has its own
    # free-tier token-per-minute budget (8k), so three models ≈ 3x the throughput.
    GROQ_MODELS_BULK: str = "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b"
    LLM_PROVIDERS_BULK: str = "groq,openai,ollama"
    GROQ_TIMEOUT_S: float = 30.0

    # --- Ollama (local models) ---
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    # Instruct (non-thinking) build: the plain "qwen3:4b" tag is now thinking-only and leaks its reasoning.
    OLLAMA_MODEL: str = "qwen3:4b-instruct-2507-q4_K_M"
    OLLAMA_NUM_CTX: int = 6144          # 8192 spilled to CPU on a 4 GB RTX 3050; 6144 still fits our ~4k-token prompts
    OLLAMA_KEEP_ALIVE: str = "30m"      # keep the model loaded between messages
    OLLAMA_NUM_GPU: int = 99            # layers on GPU; 99 = all. Ollama's own estimate left 32% on CPU (3x slower). 0 = let Ollama decide
    OLLAMA_THINK: bool = False          # disable reasoning mode on qwen3-style models for speed
    OLLAMA_TIMEOUT_S: float = 120.0     # first load of the model from disk is slow
    OLLAMA_CONNECT_TIMEOUT_S: float = 2.0  # fail fast when Ollama isn't running

    # --- Any OpenAI-compatible API, as a second hosted provider ("openai") ---
    # Spreads book reading over a second free quota when Groq's daily limit runs
    # out. Skipped while OPENAI_COMPAT_API_KEY is empty. Examples:
    #   Gemini:     https://generativelanguage.googleapis.com/v1beta/openai   gemini-2.5-flash
    #   OpenRouter: https://openrouter.ai/api/v1                              <any model id>
    #   Cerebras:   https://api.cerebras.ai/v1                                <model id>
    OPENAI_COMPAT_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    OPENAI_COMPAT_API_KEY: str = ""
    OPENAI_COMPAT_MODEL: str = "gemini-2.5-flash"
    OPENAI_COMPAT_TIMEOUT_S: float = 60.0

    # --- LLM provider routing (comma-separated, tried in order) ---
    # Ollama doesn't exist on Render, so go straight to the hosted ones there.
    # Providers that aren't configured ("openai" without a key) are skipped.
    LLM_PROVIDERS: str = "groq,openai" if os.getenv("RENDER") else "ollama,groq,openai"
    # Per-task overrides; empty = use LLM_PROVIDERS.
    LLM_PROVIDERS_EXTRACTION: str = "groq,openai,ollama"  # needs the big model most
    LLM_PROVIDERS_CHAT: str = ""
    LLM_PROVIDERS_GROUP_CHAT: str = ""
    LLM_PROVIDERS_ROUTER: str = ""
    LLM_FAILURE_THRESHOLD: int = 3      # consecutive failures before skipping a provider
    LLM_COOLDOWN_S: int = 60            # how long to skip it

    # --- Fair use of the shared free LLM quota ---
    CHAT_PER_MINUTE: int = 8            # 1:1 messages per user per minute
    GROUP_CHAT_PER_MINUTE: int = 4      # group turns per user per minute (each runs several replies)
    UPLOADS_PER_DAY: int = 5            # books per user per 24 h (reading one uses much of Groq's daily quota)
    LOGIN_FAILURES: int = 5             # failed logins per username+IP per 10 minutes
    SPOILER_GUARD: bool = True          # check replies under a reading limit with an extra small LLM call
    RESUME_MAX_ATTEMPTS: int = 3        # restarts a cut-off upload is resumed after

    # --- Error tracking (optional) ---
    SENTRY_DSN: str = ""

    # --- Embeddings / retrieval ---
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    EMBEDDING_DIM: int = 384                     # must match EMBEDDING_MODEL; fixed in the book_chunks schema
    EMBEDDING_CACHE_DIR: str = "./data/models"   # persistent; %TEMP% gets cleaned on Windows
    WARM_EMBEDDER_ON_STARTUP: bool = os.getenv("RENDER") is None  # preload locally; stay lazy on 512 MB Render
    CHUNK_SIZE_CHARS: int = 1500
    CHUNK_OVERLAP_CHARS: int = 200
    RETRIEVAL_TOP_K: int = 6

    # --- Storage paths & DB ---
    CHROMA_PERSIST_DIR: str = "./data/chroma"    # legacy; only read by scripts/migrate_chroma_to_db.py
    UPLOAD_DIR: str = "./data/uploads"
    DATABASE_PATH: str = "./data/narrava.db"
    DATABASE_URL: str = ""

    # --- Misc ---
    MAX_CHARACTERS_TO_EXTRACT: int = 40   # chapter-wise reading finds whole casts (anthologies need 20+)

    # --- Memory budget (tuned for Render's 512 MB free tier) ---
    MAX_FILE_SIZE_MB: int = 10              # max upload size (down from 25)
    UPLOAD_WORKERS: int = 1                 # books processed at once; more queue up
    MAX_BOOKS_IN_MEMORY: int = 5            # LRU eviction after this many
    MAX_CHAT_MESSAGES_PER_CHARACTER: int = 20  # ring-buffer per character
    INDEX_BATCH_SIZE: int = 32              # chunks embedded per batch (down from 64)
    MEMORY_LIMIT_MB: int = 512              # hard ceiling (Render free tier)
    MEMORY_REFUSE_THRESHOLD_PCT: float = 0.95  # refuse only at 95% of limit
    ENABLE_MEMORY_GUARD: bool = os.getenv("RENDER") is not None or os.getenv("ENABLE_MEMORY_GUARD") == "true"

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