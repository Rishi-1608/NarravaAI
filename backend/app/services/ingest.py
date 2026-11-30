"""
The book-ingest pipeline, run as a background job:

    reading     PDF -> per-page text + outline + metadata      (progress: pages)
                -> sections (chapters.py)
                -> the book row is created, status 'reading'
    characters  every window of every chapter -> cast          (progress: windows)
                (book_reader.py: rotating Groq models, local model as overflow)
                Characters are published as they are found: the book shows on
                the shelf, and can be chatted with, from its first character.
      + in parallel:
    indexing    chunks tagged with their chapter -> vectors    (progress: chunks)
                committed batch by batch, so early chats already get passages

The book becomes 'ready' once every chapter is read. Every failure is recorded
on the job as a plain-language message. A book with no characters is rolled
back; a book whose reading failed part-way keeps the characters already found.
"""
from __future__ import annotations

import gc
import logging
import os
import threading
import time

from app.models.schemas import BookUploadResponse, CharacterProfile
from app.services import book_reader, chapters, db, epub_parser, jobs, okf, pdf_parser, store, vector_store
from app.services.book_reader import keys_match, merge_findings
from app.services.llm_client import LLMError
from app.services.memory_guard import log_memory

logger = logging.getLogger(__name__)

METHOD_LABEL = {
    "outline": "from the book's table of contents",
    "headings": "from its chapter headings",
    "fixed": "in 15-page sections (no chapters found)",
}

# Re-merge and publish the cast at most this often while reading (the first
# character is published at once). Each publish is one DB round trip.
PUBLISH_EVERY_S = 8.0


def _fail(job_id: str, message: str) -> None:
    jobs.update(job_id, status="failed", stage="failed", progress=None, error=message)


def _profile(c: dict, cid: str) -> CharacterProfile:
    return CharacterProfile(
        **{k: v for k, v in c.items() if not k.startswith("_") and k != "id"},
        id=cid,
        chapters=c.get("_sections", []),
        role="lead" if c.get("_central") else "supporting",
    )


class CastPublisher:
    """Writes the cast-so-far to the book while it is still being read.

    The merge re-runs over all findings each time, so a person's name, profile
    and even who they were merged with can change as more chapters are read.
    Ids must not change, since chats are keyed by them: each merged person is
    matched to an already-published id by their merge keys, and only new
    people get new ids.
    """

    def __init__(self, book_id: str, author: str, on_count=None):
        self.book_id = book_id
        self.author = author
        self.on_count = on_count
        self._keys: dict[str, set[str]] = {}   # published id -> merge keys seen for it
        self._written: dict[str, str] = {}     # published id -> profile JSON last written
        self._last_at = 0.0
        self.profiles: list[CharacterProfile] = []
        self.cast: list[dict] = []             # last published cast (with _notes), and
        self.ids: list[str] = []               # the id each entry was published under

    @property
    def count(self) -> int:
        return len(self._written)

    def seed(self, existing: list[CharacterProfile]) -> None:
        """Resuming a book: keep the ids its characters (and their chats) already have."""
        for c in existing:
            self._keys[c.id] = book_reader._merge_keys(c.name, list(c.aliases or []))
            self._written[c.id] = c.model_dump_json()

    def from_findings(self, findings: list, final: bool = False) -> None:
        if not final and self._written and time.monotonic() - self._last_at < PUBLISH_EVERY_S:
            return
        self.publish(merge_findings(findings, self.author), final=final)

    def _id_for(self, c: dict, claimed: set[str]) -> str:
        keys = c["_keys"]
        free = [pid for pid in self._keys if pid not in claimed]
        # Exact key overlap first, then the merge's own fuzzy name match.
        for fuzzy in (False, True):
            for pid in free:
                if keys_match(keys, self._keys[pid], fuzzy=fuzzy):
                    return pid
        cid, n = c["id"], 2
        while cid in self._keys or cid in claimed:
            cid, n = f"{c['id']}_{n}", n + 1
        return cid

    def publish(self, cast: list[dict], final: bool = False) -> None:
        self._last_at = time.monotonic()
        claimed: set[str] = set()
        profiles = []
        for c in cast:
            cid = self._id_for(c, claimed)
            claimed.add(cid)
            self._keys[cid] = self._keys.get(cid, set()) | c["_keys"]
            profiles.append(_profile(c, cid))

        changed = [p for p in profiles if self._written.get(p.id) != p.model_dump_json()]
        db.save_characters(self.book_id, changed)
        for p in changed:
            self._written[p.id] = p.model_dump_json()

        if final:
            # People merged into someone else, or pushed out of the cast. Keep
            # any that a reader has already chatted with or grouped.
            stale = [pid for pid in self._written if pid not in claimed]
            deleted = db.delete_unused_characters(self.book_id, stale)
            for pid in deleted:
                self._written.pop(pid, None)
                self._keys.pop(pid, None)
            if len(stale) > len(deleted):
                logger.info("Book %s keeps %d superseded characters that have chats", self.book_id, len(stale) - len(deleted))

        self.profiles = profiles
        self.cast, self.ids = cast, [p.id for p in profiles]
        if changed and self.on_count:
            self.on_count(self.count)


def run(job_id: str, file_bytes: bytes, filename: str, user_id: int, resume_book_id: str | None = None) -> None:
    """Read one uploaded book (PDF or EPUB). resume_book_id: carry on with a
    book whose reading was cut off by a restart, keeping its characters' ids."""
    # --- 1. Reading -------------------------------------------------------
    is_epub = epub_parser.looks_like_epub(file_bytes)
    parser = epub_parser if is_epub else pdf_parser
    kind = "EPUB" if is_epub else "PDF"
    jobs.update(job_id, stage="reading", progress=0.0, message=f"Opening the {kind}…")

    def on_page(done: int, total: int) -> None:
        if done == total or done % 5 == 0:
            jobs.update(job_id, progress=done / total, message=f"Page {done} of {total}")

    try:
        pages = parser.read_pages(file_bytes, on_page=on_page)
        outline = parser.read_outline(file_bytes)
        meta = parser.read_metadata(file_bytes)
    except ValueError as e:  # e.g. scanned/image-only PDF, damaged EPUB
        return _fail(job_id, str(e))
    except Exception:
        logger.exception("Job %s: %s parsing failed", job_id, kind)
        return _fail(job_id, f"This {kind} couldn't be read. Check that it opens normally and has selectable text.")

    sections, method = chapters.detect_sections(pages, outline)
    del pages
    readable = [s for s in sections if s.kind != "skip"]
    title = meta.get("title") or os.path.splitext(filename or "")[0].strip() or "Untitled"
    meta["title"] = title
    log_memory("ingest:after_read")
    logger.info("Job %s: %d sections (%d readable) via %s", job_id, len(sections), len(readable), method)
    if not readable:
        return _fail(job_id, f"No readable chapters were found in this {kind}.")

    chunks: list[str] = []
    chunk_sections: list[int] = []
    for s in readable:
        for ch in pdf_parser.chunk_text(s.text):
            chunks.append(ch)
            chunk_sections.append(s.idx)
    num_chunks = len(chunks)

    # The book exists from here on, hidden from the shelf until its first character.
    if resume_book_id:
        book_id = resume_book_id
        db.set_book_status(book_id, "reading")
    else:
        book_id = store.create_book(title=title, characters=[], num_chunks=num_chunks, user_id=user_id, status="reading")
        # Keep the file until the reading is done, so a restart can resume it.
        try:
            db.save_pending_upload(book_id, user_id, filename or f"book.{kind.lower()}", file_bytes)
        except Exception:
            logger.exception("Job %s: couldn't keep the file for resuming", job_id)
    del file_bytes
    gc.collect()
    jobs.update(job_id, book_id=book_id)

    def rollback(reason: str) -> None:
        if resume_book_id:
            # The book was on the shelf (with chats) before this attempt: keep it.
            logger.warning("Job %s: resumed reading of book %s stopped (%s)", job_id, book_id, reason)
            return
        logger.warning("Job %s: rolling back book %s (%s)", job_id, book_id, reason)
        try:
            store.delete_book(book_id, user_id=user_id)
        except Exception:
            logger.exception("Rollback of book %s failed", book_id)

    def save_sections() -> None:
        db.save_chapters(book_id, [
            {"idx": s.idx, "title": s.title, "part": s.part, "kind": s.kind,
             "start_page": s.start_page, "end_page": s.end_page, "summary": s.summary}
            for s in sections
        ])

    try:
        save_sections()
    except Exception:
        logger.exception("Job %s: saving chapters failed", job_id)
        rollback("chapters")
        return _fail(job_id, "We couldn't save this book. Upload it again in a minute.")

    # --- 2b. Indexing, in parallel with the reading --------------------------
    index_state = {"done": 0, "total": num_chunks, "error": None}
    stage = {"name": "characters"}

    def on_indexed(done: int, total: int) -> None:
        index_state["done"] = done
        if stage["name"] == "indexing":
            jobs.update(job_id, progress=done / total, message=f"Indexed {done} of {total} passages")

    def index() -> None:
        try:
            vector_store.index_chunks(book_id, chunks, on_progress=on_indexed, chunk_sections=chunk_sections)
        except Exception as e:
            logger.exception("Job %s: indexing failed for book %s", job_id, book_id)
            index_state["error"] = e

    indexer = threading.Thread(target=index, name=f"index-{book_id}", daemon=True)
    indexer.start()

    # --- 2. Characters: read every chapter, publishing as we go --------------
    total_windows = sum(len(s.windows) for s in readable)
    jobs.update(
        job_id, stage="characters", progress=0.0,
        message=f"Found {len(readable)} chapters {METHOD_LABEL[method]} · reading {total_windows} parts",
    )

    publisher = CastPublisher(book_id, meta.get("author") or "", on_count=lambda n: jobs.update(job_id, characters_found=n))
    if resume_book_id:
        publisher.seed(db.get_characters(book_id, user_id=user_id))

    def on_window(done: int, total: int, label: str) -> None:
        found = f" · {publisher.count} characters so far" if publisher.count else ""
        jobs.update(job_id, progress=done / total, message=f"Read {done} of {total} parts{found} · {label[:60]}")

    findings: list = []
    read_error: str | None = None
    summaries: dict[int, str] = {}
    try:
        cast, summaries = book_reader.read_book(
            sections, meta, on_progress=on_window, findings_out=findings, on_partial=publisher.from_findings,
        )
        publisher.publish(cast, final=True)
    except LLMError:
        logger.exception("Job %s: chapter reading failed", job_id)
        read_error = "The AI service couldn't read enough of this book right now. Wait a minute and upload it again."
    except Exception:
        logger.exception("Job %s: chapter reading crashed", job_id)
        read_error = "We couldn't work out the characters in this book. Upload it again."

    if read_error and findings:
        # Keep what was read: chats may already have started with these characters.
        try:
            publisher.publish(merge_findings(findings, meta.get("author") or ""), final=True)
        except Exception:
            logger.exception("Job %s: publishing the partial cast failed", job_id)

    if not publisher.count:
        indexer.join()
        rollback("no characters")
        return _fail(job_id, read_error or "No characters could be found in this PDF.")

    # --- 3. Wait for the indexer --------------------------------------------
    if indexer.is_alive():
        stage["name"] = "indexing"
        d = index_state["done"]
        jobs.update(job_id, stage="indexing", progress=d / num_chunks if num_chunks else None,
                    message=f"Indexed {d} of {num_chunks} passages")
        indexer.join()
    if index_state["error"] is not None:
        rollback("indexing failed")
        return _fail(job_id, "We read the book but couldn't finish indexing its passages. Upload it again in a minute.")

    for s in sections:
        s.summary = summaries.get(s.idx, "")
    try:
        save_sections()
    except Exception:
        logger.exception("Job %s: saving chapter summaries failed", job_id)

    # --- 4. The book's OKF wiki (no LLM calls: built from the reading notes) --
    jobs.update(job_id, message="Writing the book's wiki…")
    try:
        pages = okf.build(meta, sections, publisher.cast, publisher.ids)
        db.save_wiki(book_id, pages)
        logger.info("Job %s: wiki with %d pages for book %s", job_id, len(pages), book_id)
    except Exception:  # chat falls back to the short profiles
        logger.exception("Job %s: building the wiki failed", job_id)
    db.set_book_status(book_id, "ready")
    try:
        db.delete_pending_upload(book_id)
    except Exception:
        logger.exception("Job %s: couldn't drop the kept file", job_id)

    characters = db.get_characters(book_id, user_id=user_id)
    del chunks, sections, findings
    gc.collect()
    log_memory("ingest:done")

    result = BookUploadResponse(book_id=book_id, title=title, num_chunks=num_chunks, characters=characters)
    message = "Ready" if not read_error else f"Some parts couldn't be read · kept {len(characters)} characters"
    jobs.update(job_id, status="done", stage="done", progress=1.0, message=message,
                characters_found=publisher.count, result=result.model_dump())



def resume_interrupted() -> int:
    """At startup: carry on reading books a restart cut off. Runs them through
    the normal upload queue (one at a time). Returns how many were queued."""
    from app.core.config import settings

    try:
        pending = db.claim_resumable_uploads(settings.RESUME_MAX_ATTEMPTS)
    except Exception:
        logger.exception("Couldn't look for interrupted uploads")
        return 0
    for row in pending:
        data = db.get_pending_upload_data(row["book_id"])
        if not data:
            continue
        job = jobs.create(row["user_id"], row["filename"])
        jobs.update(job["job_id"], book_id=row["book_id"], message="Picking up where the reading stopped…")
        jobs.submit(job["job_id"], run, data, row["filename"], row["user_id"], row["book_id"])
        logger.info("Resuming the reading of book %s (attempt %d)", row["book_id"], row["attempts"] + 1)
    return len(pending)
