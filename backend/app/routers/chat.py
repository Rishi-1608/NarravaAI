from fastapi import APIRouter, HTTPException, Depends

from app.models.schemas import ChatRequest, ChatResponse
from app.routers.auth import get_current_user
from app.services import persona_chat, store

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/{book_id}/{character_id}", response_model=ChatResponse)
async def chat_with_character(
    book_id: str,
    character_id: str,
    body: ChatRequest,
    scenario: str | None = None,
    current_user: dict = Depends(get_current_user),
):
    book = store.get_book(book_id, user_id=current_user["id"])
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")

    character = store.get_character(book_id, character_id, user_id=current_user["id"])
    if not character:
        raise HTTPException(status_code=404, detail="Character not found in this book.")

    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    try:
        reply, num_chunks = persona_chat.generate_reply(
            book_id, character, body.message, user_id=current_user["id"], scenario=scenario
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Chat generation failed: {e}")

    return ChatResponse(
        character_id=character_id,
        reply=reply,
        used_context_chunks=num_chunks,
    )


@router.get("/{book_id}/{character_id}/history", response_model=list[dict])
async def get_chat_history(
    book_id: str,
    character_id: str,
    scenario: str | None = None,
    current_user: dict = Depends(get_current_user),
):
    book = store.get_book(book_id, user_id=current_user["id"])
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")

    character = store.get_character(book_id, character_id, user_id=current_user["id"])
    if not character:
        raise HTTPException(status_code=404, detail="Character not found in this book.")

    return store.get_history(book_id, character_id, user_id=current_user["id"], limit=50, scenario=scenario)
