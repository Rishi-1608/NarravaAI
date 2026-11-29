from fastapi import APIRouter, HTTPException, Depends

from app.models.schemas import CharactersResponse, BookInfo, CharacterProfile
from app.routers.auth import get_current_user
from app.services import jobs, store, db

router = APIRouter(prefix="/books", tags=["characters"])


def _status(book: dict) -> tuple[str, dict | None]:
    """(status, live job). A 'reading' book that no job in this process is
    reading was cut off by a restart: its characters so far stay usable."""
    status = book.get("status") or "ready"
    if status != "reading":
        return status, None
    job = jobs.for_book(book["id"])
    return ("reading", job) if job else ("interrupted", None)


@router.get("", response_model=list[BookInfo])
def list_books(current_user: dict = Depends(get_current_user)):
    books = db.get_books_by_user(current_user["id"])
    out = []
    for b in books:
        status, _ = _status(b)
        num_characters = int(b.get("num_characters") or 0)
        if status != "ready" and not num_characters:
            continue  # on the shelf from its first character
        out.append(BookInfo(
            id=b["id"],
            title=b["title"],
            num_chunks=b["num_chunks"],
            created_at=str(b["created_at"]) if b.get("created_at") else None,
            status=status,
            num_characters=num_characters,
        ))
    return out


@router.get("/all/characters", response_model=list[CharacterProfile])
def list_all_characters(current_user: dict = Depends(get_current_user)):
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
def list_characters(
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

    status, job = _status(book)
    return CharactersResponse(
        book_id=book_id,
        characters=chars,
        status=status,
        progress=job["progress"] if job and job["stage"] == "characters" else None,
        message=job["message"] if job else "",
    )


@router.delete("/{book_id}")
def delete_book(
    book_id: str,
    current_user: dict = Depends(get_current_user),
):
    success = store.delete_book(book_id, user_id=current_user["id"])
    if not success:
        raise HTTPException(status_code=404, detail="Book not found or unauthorized.")
    return {"status": "deleted", "book_id": book_id}

