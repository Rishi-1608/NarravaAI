"""
Background job registry for long-running uploads.

POST /upload returns immediately with a job id; the work runs on a small
thread pool and records its stage/progress here, which the frontend polls
via GET /upload/jobs/{id}.

State is in memory (one process, like the app itself on Render/local). A
server restart loses in-flight jobs, and the frontend reports that as a
failed upload. Pool size is 1 by default so two big books never parse and
embed at once on a 512 MB host; extra uploads wait in the queue.
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings

logger = logging.getLogger(__name__)

# Stages in order; the frontend renders them as a timeline.
STAGES = ("queued", "reading", "characters", "indexing", "done")
TERMINAL = {"done", "failed"}
JOB_TTL_S = 60 * 60  # finished jobs are forgotten after an hour

_executor = ThreadPoolExecutor(max_workers=settings.UPLOAD_WORKERS, thread_name_prefix="upload")
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def _now() -> float:
    return time.time()


def _prune() -> None:
    cutoff = _now() - JOB_TTL_S
    for jid in [j for j, job in _jobs.items() if job["status"] in TERMINAL and job["updated_at"] < cutoff]:
        _jobs.pop(jid, None)


def create(user_id: int, filename: str) -> dict:
    with _lock:
        _prune()
        job = {
            "job_id": uuid.uuid4().hex,
            "user_id": user_id,
            "filename": filename,
            "status": "queued",       # queued | running | done | failed
            "stage": "queued",        # one of STAGES (or "failed")
            "progress": None,         # 0..1 within the current stage, None = indeterminate
            "message": "Waiting for the reader…",
            "book_id": None,          # set as soon as the book exists (before its cast is complete)
            "characters_found": 0,    # characters on the shelf so far
            "result": None,           # BookUploadResponse dict when done
            "error": None,            # user-facing message when failed
            "created_at": _now(),
            "updated_at": _now(),
        }
        _jobs[job["job_id"]] = job
        return dict(job)


def update(job_id: str, **fields) -> None:
    with _lock:
        job = _jobs.get(job_id)
        if not job:
            return
        job.update(fields)
        job["updated_at"] = _now()


def get(job_id: str, user_id: int) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        if not job or job["user_id"] != user_id:
            return None
        return dict(job)


def active_for_user(user_id: int) -> dict | None:
    with _lock:
        for job in _jobs.values():
            if job["user_id"] == user_id and job["status"] not in TERMINAL:
                return dict(job)
    return None


def for_book(book_id: str) -> dict | None:
    """The in-flight job that is reading this book, if this process has one."""
    with _lock:
        for job in _jobs.values():
            if job["book_id"] == book_id and job["status"] not in TERMINAL:
                return dict(job)
    return None


def submit(job_id: str, fn, *args) -> None:
    def runner():
        update(job_id, status="running")
        try:
            fn(job_id, *args)
        except Exception:  # last-resort guard; ingest reports its own failures
            logger.exception("Job %s crashed", job_id)
            update(job_id, status="failed", stage="failed", error="Something went wrong while reading the book. Upload it again.")

    _executor.submit(runner)
