"""
Share a conversation as a public, read-only page.

POST   /share                 -> {id}   snapshot of one 1:1 chat (owner only)
GET    /share/{id}            -> the snapshot (no login needed)
DELETE /share/{id}            -> unshare (owner only)

A share is a copy taken when it is made: later messages aren't added, and
deleting the book deletes its shares.
"""
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.routers.auth import get_current_user
from app.services import db, store

router = APIRouter(prefix="/share", tags=["share"])
MAX_MESSAGES = 60


class ShareRequest(BaseModel):
    book_id: str
    character_id: str
    scenario: str | None = None


@router.post("")
def create_share(body: ShareRequest, current_user: dict = Depends(get_current_user)):
    book = store.get_book(body.book_id, user_id=current_user["id"])
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")
    character = book["characters"].get(body.character_id)
    if not character:
        raise HTTPException(status_code=404, detail="Character not found in this book.")
    history = store.get_history(body.book_id, body.character_id, user_id=current_user["id"],
                                limit=MAX_MESSAGES, scenario=body.scenario)
    if not history:
        raise HTTPException(status_code=400, detail="There's nothing to share yet.")
    share_id = secrets.token_urlsafe(9)
    db.create_shared_chat(share_id, current_user["id"], body.book_id, body.character_id, book["title"],
                          character.name, body.scenario,
                          [{"role": h["role"], "content": h["content"]} for h in history])
    return {"id": share_id}


@router.get("/{share_id}")
def read_share(share_id: str):
    shared = db.get_shared_chat(share_id)
    if not shared:
        raise HTTPException(status_code=404, detail="This shared chat doesn't exist or was removed.")
    return shared


@router.delete("/{share_id}")
def delete_share(share_id: str, current_user: dict = Depends(get_current_user)):
    if not db.delete_shared_chat(share_id, current_user["id"]):
        raise HTTPException(status_code=404, detail="Share not found.")
    return {"status": "deleted"}
