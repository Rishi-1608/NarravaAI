from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.routers import chat, characters, upload

app = FastAPI(
    title="Novel Character Chat API",
    description=(
        "Upload a novel PDF, get back its characters, and chat with any of "
        "them — including psychologically-consistent answers for things the "
        "novel never states outright."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router)
app.include_router(characters.router)
app.include_router(chat.router)


@app.get("/health", tags=["meta"])
async def health_check():
    return {"status": "ok"}
