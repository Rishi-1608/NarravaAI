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
    book_id: str | None = None
    chapters: list[int] = Field(default_factory=list)  # section idxs where they appear
    role: str = ""  # "lead" | "supporting" | "" (books ingested before roles existed)


class CrossBookCharacterDescriptor(BaseModel):
    book_id: str
    character_id: str


class BookUploadResponse(BaseModel):
    book_id: str
    title: str
    num_chunks: int
    characters: list[CharacterProfile]


class UploadJob(BaseModel):
    """Background upload job, polled by the frontend."""
    job_id: str
    filename: str
    status: str                      # queued | running | done | failed
    stage: str                       # queued | reading | characters | indexing | done | failed
    progress: float | None = None    # 0..1 within the stage; None = indeterminate
    message: str = ""
    book_id: str | None = None       # the book is on the shelf (and chattable) once characters_found > 0
    characters_found: int = 0
    result: BookUploadResponse | None = None
    error: str | None = None
    created_at: float
    updated_at: float


class CharactersResponse(BaseModel):
    book_id: str
    characters: list[CharacterProfile]
    status: str = "ready"            # ready | reading (more characters coming) | interrupted
    progress: float | None = None    # 0..1 while reading
    message: str = ""
    has_wiki: bool = False           # an OKF wiki was built (books read since the wiki existed)
    chapters: list["ChapterInfo"] = Field(default_factory=list)  # readable chapters, for the spoiler limit


class ChapterInfo(BaseModel):
    idx: int
    title: str
    part: str = ""


class WikiPageInfo(BaseModel):
    path: str
    kind: str
    title: str
    summary: str | None = None
    content: str | None = None


class ChatRequest(BaseModel):
    message: str
    until_chapter: int | None = None  # spoiler limit: the reader has read up to this chapter idx


class ChatResponse(BaseModel):
    character_id: str
    reply: str
    used_context_chunks: int


# ---------------------------------------------------------------------------
# Group chat
# ---------------------------------------------------------------------------

class GroupCreateRequest(BaseModel):
    name: str = ""  # optional — auto-generated from members if blank
    character_ids: list[str] = Field(default_factory=list)
    characters: list[CrossBookCharacterDescriptor] = Field(default_factory=list)


class GroupInfo(BaseModel):
    group_id: str
    book_id: str | None = None
    name: str
    character_ids: list[str] = Field(default_factory=list)
    characters: list[CrossBookCharacterDescriptor] = Field(default_factory=list)


class GroupMembersUpdateRequest(BaseModel):
    character_ids: list[str] = Field(default_factory=list)  # for backwards compatibility
    characters: list[CrossBookCharacterDescriptor] = Field(default_factory=list)


class GroupChatRequest(BaseModel):
    message: str
    until_chapter: int | None = None  # spoiler limit (book groups only)


class GroupChatTurnMessage(BaseModel):
    character_id: str
    character_name: str
    reply: str
    used_context_chunks: int


class GroupChatResponse(BaseModel):
    group_id: str
    messages: list[GroupChatTurnMessage]  # 0+ characters may speak per turn


class GroupHistoryMessage(BaseModel):
    role: str  # "user" | "character"
    character_id: str | None = None
    character_name: str | None = None
    content: str


class GroupHistoryResponse(BaseModel):
    group_id: str
    name: str
    character_ids: list[str] = Field(default_factory=list)
    characters: list[CrossBookCharacterDescriptor] = Field(default_factory=list)
    messages: list[GroupHistoryMessage]


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

class UserAuthRequest(BaseModel):
    username: str
    password: str


class UserAuthResponse(BaseModel):
    token: str
    user_id: int
    username: str


class UserResponse(BaseModel):
    user_id: int
    username: str


class BookInfo(BaseModel):
    id: str
    title: str
    num_chunks: int
    created_at: str | None = None
    status: str = "ready"            # ready | reading | interrupted
    num_characters: int = 0

    class Config:
        from_attributes = True
        json_encoders = {
            object: str
        }



