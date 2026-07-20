from fastapi import APIRouter, HTTPException

from app.models.schemas import CharactersResponse
from app.services import store

router = APIRouter(prefix="/books", tags=["characters"])


@router.get("/{book_id}/characters", response_model=CharactersResponse)
async def list_characters(book_id: str):
    book = store.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")

    return CharactersResponse(
        book_id=book_id,
        characters=list(book["characters"].values()),
    )
