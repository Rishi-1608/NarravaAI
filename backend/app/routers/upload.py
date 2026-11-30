"""
Uploads run as background jobs:

    POST /upload              -> 202 {job_id, ...}   validates the file and queues it
    GET  /upload/jobs/{id}    -> job status/progress, with the book once done
    GET  /upload/jobs/active  -> the caller's in-flight job, if any (resume after refresh)
"""
import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.core.config import settings
from app.models.schemas import UploadJob
from app.routers.auth import get_current_user
from datetime import datetime, timedelta, timezone

from app.services import db, epub_parser, ingest, jobs
from app.services.memory_guard import check_memory_budget, log_memory

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/upload", tags=["upload"])

ALLOWED_CONTENT_TYPES = {"application/pdf", "application/x-pdf", "application/epub+zip", "application/octet-stream", ""}


def _public(job: dict) -> UploadJob:
    return UploadJob(**{k: v for k, v in job.items() if k != "user_id"})


@router.post("", response_model=UploadJob, status_code=202)
def upload_novel(file: UploadFile = File(...), current_user: dict = Depends(get_current_user)):
    ok, rss = check_memory_budget()
    if not ok:
        raise HTTPException(status_code=503, detail=f"The server is busy ({rss:.0f} MB in use). Try again in a minute.")

    if (file.content_type or "") not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail="That file isn't a PDF or EPUB. Export the book as one and try again.")

    if jobs.active_for_user(current_user["id"]):
        raise HTTPException(status_code=409, detail="A book is already being read for you. Wait for it to finish, then upload the next one.")
    recent = db.count_books_created_since(current_user["id"], datetime.now(timezone.utc) - timedelta(days=1))
    if recent >= settings.UPLOADS_PER_DAY:
        raise HTTPException(status_code=429, detail=f"You can add {settings.UPLOADS_PER_DAY} books a day on the free AI service. Try again tomorrow.")

    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    # Read at most limit+1 bytes so an oversized upload is never fully buffered.
    file_bytes = file.file.read(max_bytes + 1)
    if len(file_bytes) > max_bytes:
        raise HTTPException(status_code=400, detail=f"That file is over {settings.MAX_FILE_SIZE_MB} MB. Try a smaller one.")
    if not (file_bytes.lstrip()[:5].startswith(b"%PDF") or epub_parser.looks_like_epub(file_bytes)):
        raise HTTPException(status_code=400, detail="That file doesn't look like a real PDF or EPUB. Export it again and retry.")
    log_memory("upload:received")

    job = jobs.create(current_user["id"], file.filename or "book.pdf")
    jobs.submit(job["job_id"], ingest.run, file_bytes, file.filename or "", current_user["id"])
    return _public(job)


# Declared before /jobs/{job_id} so "active" isn't captured as a job id.
@router.get("/jobs/active", response_model=UploadJob | None)
def active_job(current_user: dict = Depends(get_current_user)):
    job = jobs.active_for_user(current_user["id"])
    return _public(job) if job else None


@router.get("/jobs/{job_id}", response_model=UploadJob)
def job_status(job_id: str, current_user: dict = Depends(get_current_user)):
    job = jobs.get(job_id, current_user["id"])
    if not job:
        raise HTTPException(status_code=404, detail="That upload is no longer tracked. If the server restarted, upload the book again.")
    return _public(job)
