from fastapi import APIRouter, HTTPException, Depends, Response

from app.models.schemas import CharactersResponse, BookInfo, ChapterInfo, CharacterProfile, WikiPageInfo
from app.routers.auth import get_current_user
from app.services import db, jobs, okf, store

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
        has_wiki=db.has_wiki(book_id),
        chapters=[
            ChapterInfo(idx=c["idx"], title=c["title"], part=c.get("part") or "")
            for c in db.get_chapters(book_id) if c["kind"] != "skip"
        ],
    )


# --- OKF wiki ----------------------------------------------------------------

def _own_book(book_id: str, user_id: int) -> dict:
    book = db.get_book(book_id, user_id=user_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")
    return book


@router.get("/{book_id}/wiki", response_model=list[WikiPageInfo])
def list_wiki(book_id: str, current_user: dict = Depends(get_current_user)):
    _own_book(book_id, current_user["id"])
    return [WikiPageInfo(**p) for p in db.list_wiki(book_id)]


@router.get("/{book_id}/wiki/page", response_model=WikiPageInfo)
def get_wiki_page(book_id: str, path: str, current_user: dict = Depends(get_current_user)):
    _own_book(book_id, current_user["id"])
    page = db.get_wiki_page(book_id, path if path.endswith(".md") else f"{path}.md")
    if not page:
        raise HTTPException(status_code=404, detail="That wiki page doesn't exist.")
    return WikiPageInfo(**{k: v for k, v in page.items() if k != "prompt"})


@router.post("/{book_id}/wiki/rebuild", response_model=list[WikiPageInfo])
def rebuild_wiki(book_id: str, current_user: dict = Depends(get_current_user)):
    """Build a wiki for a book read before wikis existed, from its stored
    chapters and character profiles (no LLM calls). Books read since then
    already have a richer, chapter-by-chapter one, which is left alone."""
    book = store.get_book(book_id, user_id=current_user["id"])
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")
    if db.has_wiki(book_id):
        raise HTTPException(status_code=409, detail="This book already has a wiki.")
    status, _ = _status(book)
    if status == "reading":
        raise HTTPException(status_code=409, detail="This book is still being read; its wiki comes when it's done.")
    chapters = db.get_chapters(book_id)
    if not chapters:
        raise HTTPException(status_code=422, detail="This book has no chapter list to build a wiki from.")
    pages = okf.build_from_profiles(
        {"title": book.get("title") or "", "author": book.get("author") or ""},
        chapters,
        list(book["characters"].values()),
    )
    db.save_wiki(book_id, pages)
    return [WikiPageInfo(path=p.path, kind=p.kind, title=p.title, summary=p.summary) for p in pages]


@router.get("/{book_id}/wiki/export")
def export_wiki(book_id: str, current_user: dict = Depends(get_current_user)):
    """The whole wiki as a zip of OKF Markdown files."""
    book = _own_book(book_id, current_user["id"])
    pages = db.get_wiki_pages(book_id)
    if not pages:
        raise HTTPException(status_code=404, detail="This book has no wiki yet. Books get one when they're read again.")
    data = okf.export_zip(book["title"], pages)
    name = (okf._slug(book["title"]).replace("_", "-") or "book") + "-wiki.zip"
    return Response(content=data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.delete("/{book_id}")
def delete_book(
    book_id: str,
    current_user: dict = Depends(get_current_user),
):
    success = store.delete_book(book_id, user_id=current_user["id"])
    if not success:
        raise HTTPException(status_code=404, detail="Book not found or unauthorized.")
    return {"status": "deleted", "book_id": book_id}

