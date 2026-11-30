import logging
from fastapi import APIRouter, HTTPException, Depends

from app.models.schemas import (
    GroupChatRequest,
    GroupChatResponse,
    GroupChatTurnMessage,
    GroupCreateRequest,
    GroupHistoryMessage,
    GroupHistoryResponse,
    GroupInfo,
    GroupMembersUpdateRequest,
    CrossBookCharacterDescriptor,
)
from app.core.config import settings
from app.routers._limits import enforce
from app.routers.auth import get_current_user
from app.services import group_chat, store
from app.services.llm_client import LLMError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/groups", tags=["groups"])


def _require_book(book_id: str, user_id: int) -> dict:
    book = store.get_book(book_id, user_id=user_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")
    return book


def _require_group(book_id: str, group_id: str, user_id: int) -> dict:
    group = store.get_group(group_id, user_id=user_id)
    if not group or group["book_id"] != book_id:
        raise HTTPException(status_code=404, detail="Group not found for this book.")
    return group


def _default_name(book: dict, character_ids: list[str]) -> str:
    names = [
        book["characters"][cid].name
        for cid in character_ids
        if cid in book["characters"]
    ]
    return " & ".join(names) if names else "Group chat"


# NOTE: the /universal routes must be declared BEFORE the /{book_id} routes,
# otherwise FastAPI matches "universal" as a book_id and they all 404.
@router.post("/universal", response_model=GroupInfo)
def create_universal_group(
    body: GroupCreateRequest,
    current_user: dict = Depends(get_current_user),
):
    chars = []
    if body.characters:
        for descriptor in body.characters:
            chars.append({"book_id": descriptor.book_id, "character_id": descriptor.character_id})
    else:
        raise HTTPException(
            status_code=400, detail="Universal groups require character descriptors specifying book_id."
        )

    if len(chars) < 2:
        raise HTTPException(
            status_code=400, detail="A group chat needs at least 2 characters."
        )

    valid_characters = []
    for char in chars:
        book = store.get_book(char["book_id"], user_id=current_user["id"])
        if not book or char["character_id"] not in book["characters"]:
            raise HTTPException(
                status_code=404,
                detail=f"Character {char['character_id']} not found in book {char['book_id']}."
            )
        char_profile = book["characters"][char["character_id"]]
        char_profile.book_id = char["book_id"] # Ensure book_id is set on the object
        valid_characters.append(char_profile)

    name = body.name.strip()
    if not name:
        name = " & ".join(c.name for c in valid_characters) or "Universal Group"

    group_id = store.create_group(None, name, chars, user_id=current_user["id"])

    return GroupInfo(
        group_id=group_id,
        book_id=None,
        name=name,
        character_ids=[c.id for c in valid_characters],
        characters=[CrossBookCharacterDescriptor(book_id=c.book_id, character_id=c.id) for c in valid_characters]
    )


@router.get("/universal", response_model=list[GroupInfo])
def list_universal_groups(
    current_user: dict = Depends(get_current_user),
):
    groups = store.get_all_groups(user_id=current_user["id"])
    return [
        GroupInfo(
            group_id=g["group_id"],
            book_id=g.get("book_id"),
            name=g["name"],
            character_ids=g["character_ids"],
            characters=[CrossBookCharacterDescriptor(book_id=c["book_id"], character_id=c["character_id"]) for c in g.get("characters", [])]
        )
        for g in groups
    ]


@router.get("/universal/{group_id}", response_model=GroupHistoryResponse)
def get_universal_group(
    group_id: str,
    scenario: str | None = None,
    current_user: dict = Depends(get_current_user),
):
    group = store.get_group(group_id, user_id=current_user["id"])
    if not group:
        raise HTTPException(status_code=404, detail="Group not found.")
    
    history = store.get_group_history(group_id, user_id=current_user["id"], limit=100, scenario=scenario)

    return GroupHistoryResponse(
        group_id=group_id,
        name=group["name"],
        character_ids=group["character_ids"],
        characters=[CrossBookCharacterDescriptor(book_id=c["book_id"], character_id=c["character_id"]) for c in group.get("characters", [])],
        messages=[
            GroupHistoryMessage(
                role=h["role"],
                character_id=h.get("character_id"),
                character_name=h.get("character_name"),
                content=h["content"],
            )
            for h in history
        ],
    )


@router.post("/universal/{group_id}/chat", response_model=GroupChatResponse)
def chat_with_universal_group(
    group_id: str,
    body: GroupChatRequest,
    scenario: str | None = None,
    current_user: dict = Depends(get_current_user),
):
    group = store.get_group(group_id, user_id=current_user["id"])
    if not group:
        raise HTTPException(status_code=404, detail="Group not found.")

    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    enforce(f"group:{current_user['id']}", settings.GROUP_CHAT_PER_MINUTE, 60, "group messages")

    characters = []
    for member in group.get("characters", []):
        book = store.get_book(member["book_id"], user_id=current_user["id"])
        if book and member["character_id"] in book["characters"]:
            char_profile = book["characters"][member["character_id"]]
            char_profile.book_id = member["book_id"] # Ensure book_id is set
            characters.append(char_profile)

    if not characters:
        raise HTTPException(status_code=422, detail="This group has no valid members.")

    try:
        turns = group_chat.generate_group_reply_v2(
            group_id=group_id,
            characters=characters,
            user_message=body.message,
            user_id=current_user["id"],
            scenario=scenario,
        )
    except LLMError as e:
        logger.warning("%s failed: %s", "groups", e)
        raise HTTPException(status_code=502, detail="The AI service didn't answer. Wait a moment and send it again.")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Group chat generation failed: {e}")

    return GroupChatResponse(
        group_id=group_id,
        messages=[GroupChatTurnMessage(**t) for t in turns],
    )


@router.post("/{book_id}", response_model=GroupInfo)
def create_group(
    book_id: str,
    body: GroupCreateRequest,
    current_user: dict = Depends(get_current_user),
):
    book = _require_book(book_id, user_id=current_user["id"])

    if len(body.character_ids) < 2:
        raise HTTPException(
            status_code=400, detail="A group chat needs at least 2 characters."
        )

    unknown = [cid for cid in body.character_ids if cid not in book["characters"]]
    if unknown:
        raise HTTPException(
            status_code=404, detail=f"Unknown character id(s): {', '.join(unknown)}"
        )

    chars = [{"book_id": book_id, "character_id": cid} for cid in body.character_ids]
    name = body.name.strip() or _default_name(book, body.character_ids)
    group_id = store.create_group(book_id, name, chars, user_id=current_user["id"])

    return GroupInfo(
        group_id=group_id, book_id=book_id, name=name, character_ids=body.character_ids
    )


@router.get("/{book_id}", response_model=list[GroupInfo])
def list_groups(
    book_id: str,
    current_user: dict = Depends(get_current_user),
):
    _require_book(book_id, user_id=current_user["id"])
    groups = store.get_groups_for_book(book_id, user_id=current_user["id"])
    return [
        GroupInfo(
            group_id=g["group_id"],
            book_id=g.get("book_id"),
            name=g["name"],
            character_ids=g["character_ids"],
        )
        for g in groups
    ]


@router.get("/{book_id}/{group_id}", response_model=GroupHistoryResponse)
def get_group(
    book_id: str,
    group_id: str,
    current_user: dict = Depends(get_current_user),
):
    _require_book(book_id, user_id=current_user["id"])
    group = _require_group(book_id, group_id, user_id=current_user["id"])
    history = store.get_group_history(group_id, user_id=current_user["id"], limit=100)

    return GroupHistoryResponse(
        group_id=group_id,
        name=group["name"],
        character_ids=group["character_ids"],
        messages=[
            GroupHistoryMessage(
                role=h["role"],
                character_id=h.get("character_id"),
                character_name=h.get("character_name"),
                content=h["content"],
            )
            for h in history
        ],
    )


@router.patch("/{book_id}/{group_id}/members", response_model=GroupInfo)
def add_members(
    book_id: str,
    group_id: str,
    body: GroupMembersUpdateRequest,
    current_user: dict = Depends(get_current_user),
):
    book = _require_book(book_id, user_id=current_user["id"])
    group = _require_group(book_id, group_id, user_id=current_user["id"])

    unknown = [cid for cid in body.character_ids if cid not in book["characters"]]
    if unknown:
        raise HTTPException(
            status_code=404, detail=f"Unknown character id(s): {', '.join(unknown)}"
        )

    chars = [{"book_id": book_id, "character_id": cid} for cid in body.character_ids]
    updated = store.add_group_members(group_id, chars, user_id=current_user["id"])
    return GroupInfo(
        group_id=group_id,
        book_id=book_id,
        name=updated["name"],
        character_ids=updated["character_ids"],
    )


@router.post("/{book_id}/{group_id}/chat", response_model=GroupChatResponse)
def chat_with_group(
    book_id: str,
    group_id: str,
    body: GroupChatRequest,
    current_user: dict = Depends(get_current_user),
):
    book = _require_book(book_id, user_id=current_user["id"])
    group = _require_group(book_id, group_id, user_id=current_user["id"])

    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    enforce(f"group:{current_user['id']}", settings.GROUP_CHAT_PER_MINUTE, 60, "group messages")

    characters = [
        book["characters"][cid]
        for cid in group["character_ids"]
        if cid in book["characters"]
    ]
    if not characters:
        raise HTTPException(status_code=422, detail="This group has no valid members.")

    try:
        turns = group_chat.generate_group_reply(
            book_id=book_id,
            group_id=group_id,
            characters=characters,
            user_message=body.message,
            user_id=current_user["id"],
            until=body.until_chapter,
        )
    except LLMError as e:
        logger.warning("%s failed: %s", "groups", e)
        raise HTTPException(status_code=502, detail="The AI service didn't answer. Wait a moment and send it again.")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Group chat generation failed: {e}")

    return GroupChatResponse(
        group_id=group_id,
        messages=[GroupChatTurnMessage(**t) for t in turns],
    )
