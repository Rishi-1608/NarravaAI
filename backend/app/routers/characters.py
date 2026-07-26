from fastapi import APIRouter, HTTPException, Depends

from app.models.schemas import CharactersResponse, BookInfo, CharacterProfile
from app.routers.auth import get_current_user
from app.services import store, db

router = APIRouter(prefix="/books", tags=["characters"])


@router.get("", response_model=list[BookInfo])
async def list_books(current_user: dict = Depends(get_current_user)):
    books = db.get_books_by_user(current_user["id"])
    return [
        BookInfo(
            id=b["id"],
            title=b["title"],
            num_chunks=b["num_chunks"],
            created_at=str(b["created_at"]) if b.get("created_at") else None,
        )
        for b in books
    ]


@router.get("/all/characters", response_model=list[CharacterProfile])
async def list_all_characters(current_user: dict = Depends(get_current_user)):
    books = db.get_books_by_user(current_user["id"])
    all_chars = []
    for b in books:
        book_data = store.get_book(b["id"], user_id=current_user["id"])
        if book_data and "characters" in book_data:
            for char_id, char_profile in book_data["characters"].items():
                char_profile.book_id = b["id"]
                all_chars.append(char_profile)
    return all_chars


@router.get("/{book_id}/characters", response_model=CharactersResponse)
async def list_characters(
    book_id: str,
    current_user: dict = Depends(get_current_user),
):
    book = store.get_book(book_id, user_id=current_user["id"])
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")

    chars = []
    for c in book["characters"].values():
        c.book_id = book_id
        chars.append(c)

    return CharactersResponse(
        book_id=book_id,
        characters=chars,
    )


@router.delete("/{book_id}")
async def delete_book(
    book_id: str,
    current_user: dict = Depends(get_current_user),
):
    success = store.delete_book(book_id, user_id=current_user["id"])
    if not success:
        raise HTTPException(status_code=404, detail="Book not found or unauthorized.")
    return {"status": "deleted", "book_id": book_id}

