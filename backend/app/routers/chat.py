import logging
import json

from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse

from app.models.schemas import ChatRequest, ChatResponse
from app.core.config import settings
from app.routers._limits import enforce
from app.routers.auth import get_current_user
from app.services import persona_chat, store
from app.services.llm_client import LLMError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/{book_id}/{character_id}", response_model=ChatResponse)
def chat_with_character(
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
    enforce(f"chat:{current_user['id']}", settings.CHAT_PER_MINUTE, 60, "messages")

    try:
        reply, num_chunks = persona_chat.generate_reply(
            book_id, character, body.message, user_id=current_user["id"], scenario=scenario,
            until=body.until_chapter,
        )
    except LLMError as e:
        logger.warning("%s failed: %s", "chat", e)
        raise HTTPException(status_code=502, detail="The AI service didn't answer. Wait a moment and send it again.")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Chat generation failed: {e}")

    return ChatResponse(
        character_id=character_id,
        reply=reply,
        used_context_chunks=num_chunks,
    )


@router.post("/{book_id}/{character_id}/stream")
def stream_chat_with_character(
    book_id: str,
    character_id: str,
    body: ChatRequest,
    scenario: str | None = None,
    current_user: dict = Depends(get_current_user),
):
    """The reply as it is written, as Server-Sent Events:
    ``data: {"delta": "..."}`` pieces, then ``data: {"done": true}``, or
    ``data: {"error": "..."}`` if no AI provider answered."""
    if not store.get_book(book_id, user_id=current_user["id"]):
        raise HTTPException(status_code=404, detail="Book not found.")
    character = store.get_character(book_id, character_id, user_id=current_user["id"])
    if not character:
        raise HTTPException(status_code=404, detail="Character not found in this book.")
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    enforce(f"chat:{current_user['id']}", settings.CHAT_PER_MINUTE, 60, "messages")

    def events():
        try:
            for piece in persona_chat.stream_reply(
                book_id, character, body.message, user_id=current_user["id"],
                scenario=scenario, until=body.until_chapter,
            ):
                yield f"data: {json.dumps({'delta': piece})}\n\n"
            yield 'data: {"done": true}\n\n'
        except LLMError as e:
            logger.warning("%s failed: %s", "chat stream", e)
            yield f"data: {json.dumps({'error': 'The AI service didn' + chr(39) + 't answer. Wait a moment and send it again.'})}\n\n"
        except Exception as e:
            logger.exception("chat stream failed")
            yield f"data: {json.dumps({'error': f'Chat generation failed: {e}'})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/{book_id}/{character_id}/history", response_model=list[dict])
def get_chat_history(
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
