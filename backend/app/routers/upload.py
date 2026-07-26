import gc

from fastapi import APIRouter, File, HTTPException, UploadFile, Depends

from app.core.config import settings
from app.models.schemas import BookUploadResponse, CharacterProfile
from app.routers.auth import get_current_user
from app.services import character_extractor, pdf_parser, store, vector_store
from app.services.memory_guard import check_memory_budget, log_memory

router = APIRouter(prefix="/upload", tags=["upload"])

ALLOWED_CONTENT_TYPES = {"application/pdf"}


@router.post("", response_model=BookUploadResponse)
async def upload_novel(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    # --- Guard: refuse if we're already near the memory ceiling ----------
    ok, rss = check_memory_budget()
    if not ok:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Server is low on memory ({rss:.0f} MB used). "
                "Please try again later or upload a smaller file."
            ),
        )

    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    file_bytes = await file.read()
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"PDF is too large (max {settings.MAX_FILE_SIZE_MB} MB).",
        )

    log_memory("upload:after_read")

    # 1. Extract text + chunk in one pass (memory-optimised pipeline)
    try:
        digest_text, chunks = pdf_parser.extract_and_chunk_pdf(file_bytes)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not read PDF: {e}")

    # Free the raw PDF bytes immediately — we only need digest + chunks now
    del file_bytes
    gc.collect()

    log_memory("upload:after_extract")

    # 2. Extract characters via Groq (uses the small digest, not full text)
    try:
        title_guess, raw_characters = character_extractor.extract_characters_from_digest(
            digest_text
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Character extraction failed: {e}")

    # Free the digest — no longer needed
    del digest_text
    gc.collect()

    characters = [CharacterProfile(**c) for c in raw_characters]
    if not characters:
        raise HTTPException(
            status_code=422, detail="No characters could be identified in this PDF."
        )

    # 3. Store book + characters, then index for retrieval
    character_names = {
        c.id: [c.name, *c.aliases] for c in characters
    }
    book_id = store.create_book(
        title=title_guess or file.filename or "Untitled",
        characters=characters,
        num_chunks=len(chunks),
        user_id=current_user["id"],
    )

    try:
        vector_store.index_chunks(book_id, chunks, character_names)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Indexing failed: {e}")

    # Free chunks list after indexing
    del chunks
    gc.collect()

    log_memory("upload:done")

    return BookUploadResponse(
        book_id=book_id,
        title=title_guess or file.filename or "Untitled",
        num_chunks=store.get_book(book_id, user_id=current_user["id"])["num_chunks"],
        characters=characters,
    )
