from fastapi import APIRouter, File, HTTPException, UploadFile

from app.models.schemas import BookUploadResponse, CharacterProfile
from app.services import character_extractor, pdf_parser, store, vector_store

router = APIRouter(prefix="/upload", tags=["upload"])

ALLOWED_CONTENT_TYPES = {"application/pdf"}
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB


@router.post("", response_model=BookUploadResponse)
async def upload_novel(file: UploadFile = File(...)):
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="Please upload a PDF file.")

    file_bytes = await file.read()
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="PDF is too large (max 25MB for now).")

    # 1. Extract text
    try:
        full_text = pdf_parser.extract_text_from_pdf(file_bytes)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not read PDF: {e}")

    if len(full_text) < 500:
        raise HTTPException(
            status_code=422,
            detail="Extracted very little text — is this a scanned/image PDF?",
        )

    # 2. Extract characters via Groq
    try:
        title_guess, raw_characters = character_extractor.extract_characters(full_text)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Character extraction failed: {e}")

    characters = [CharacterProfile(**c) for c in raw_characters]
    if not characters:
        raise HTTPException(
            status_code=422, detail="No characters could be identified in this PDF."
        )

    # 3. Chunk + index the full text, tagging which characters each chunk mentions
    chunks = pdf_parser.chunk_text(full_text)
    character_names = {
        c.id: [c.name, *c.aliases] for c in characters
    }

    # 4. Store book + characters, then index for retrieval
    book_id = store.create_book(
        title=title_guess or file.filename or "Untitled",
        characters=characters,
        num_chunks=len(chunks),
    )

    try:
        vector_store.index_chunks(book_id, chunks, character_names)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Indexing failed: {e}")

    return BookUploadResponse(
        book_id=book_id,
        title=title_guess or file.filename or "Untitled",
        num_chunks=len(chunks),
        characters=characters,
    )
