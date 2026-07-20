"""
Pydantic schemas shared across routers.
These double as the "shape" we will eventually persist to the DB —
once Postgres is wired in, these map almost 1:1 to table rows.
"""
from pydantic import BaseModel, Field


class CharacterProfile(BaseModel):
    id: str  # slug, e.g. "eleanor_hart"
    name: str
    aliases: list[str] = Field(default_factory=list)
    personality_summary: str
    speech_style: str
    known_backstory: str
    key_relationships: str
    unresolved_questions: str = ""  # things the text hints at but never states outright


class BookUploadResponse(BaseModel):
    book_id: str
    title: str
    num_chunks: int
    characters: list[CharacterProfile]


class CharactersResponse(BaseModel):
    book_id: str
    characters: list[CharacterProfile]


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    character_id: str
    reply: str
    used_context_chunks: int
