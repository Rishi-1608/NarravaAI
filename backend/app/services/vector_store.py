"""
Passage store for semantic search, kept in the main database.

- Postgres (Neon / Render): a pgvector ``vector`` column; cosine distance is
  computed in SQL.
- SQLite (local, no DATABASE_URL): float32 blobs; cosine in numpy. A book is
  a few hundred to a few thousand chunks, so a scan is instant.

Passages live in the ``book_chunks`` table next to the book and are deleted
with it (ON DELETE CASCADE). They used to live in Chroma on local disk, which
Render wipes on every restart or redeploy: books survived in Postgres, their
passages didn't, and chat silently lost its grounding.

Retrieval for a character prefers chunks that mention one of their names,
then falls back to plain semantic similarity when that returns too little.
Mentions are matched at query time (a substring scan over one book's chunks),
not stored at index time: characters are still being found while the book is
indexed, and their aliases keep improving until the reading is done.

Embeddings: fastembed (local ONNX MiniLM, no torch, no API calls).
"""
import gc
import logging
import os
import re
from functools import lru_cache

# The first run downloads the ONNX embedding model (~90 MB) from Hugging Face.
# The default 10s read timeout fails on slow or busy connections.
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "30")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import numpy as np

from app.core.config import settings
from app.services import db

logger = logging.getLogger(__name__)


@lru_cache
def _get_embedder():
    from fastembed import TextEmbedding

    os.makedirs(settings.EMBEDDING_CACHE_DIR, exist_ok=True)
    return TextEmbedding(
        model_name=f"sentence-transformers/{settings.EMBEDDING_MODEL}",
        cache_dir=settings.EMBEDDING_CACHE_DIR,
    )


def warm_up() -> None:
    """Download/load the embedding model ahead of the first upload."""
    try:
        list(_get_embedder().embed(["warm up"]))
        logger.info("Embedding model ready (%s)", settings.EMBEDDING_MODEL)
    except Exception as exc:  # retried lazily on first upload
        logger.warning("Embedding model warm-up failed: %s", exc)


def embed(texts: list[str]) -> np.ndarray:
    """(n, EMBEDDING_DIM) float32 matrix."""
    return np.asarray(list(_get_embedder().embed(list(texts))), dtype=np.float32)


def vector_literal(vec) -> str:
    """pgvector text form, e.g. '[0.1,0.2]'. Avoids needing the pgvector client package."""
    return "[" + ",".join(f"{float(x):.7g}" for x in vec) + "]"


def write_rows(cursor, rows: list[tuple]) -> None:
    """rows: (book_id, chunk_index, section, content, embedding: np.ndarray)."""
    if db.is_postgres():
        import psycopg2.extras

        psycopg2.extras.execute_values(
            cursor,
            "INSERT INTO book_chunks (book_id, chunk_index, section, content, embedding) VALUES %s",
            [(b, i, s, c, vector_literal(e)) for b, i, s, c, e in rows],
            template="(%s, %s, %s, %s, %s::vector)",
        )
    else:
        cursor.executemany(
            "INSERT INTO book_chunks (book_id, chunk_index, section, content, embedding) VALUES (?, ?, ?, ?, ?)",
            [(b, i, s, c, np.asarray(e, dtype=np.float32).tobytes()) for b, i, s, c, e in rows],
        )


def index_chunks(
    book_id: str,
    chunks: list[str],
    on_progress=None,
    chunk_sections: list[int] | None = None,
) -> None:
    """Embed and store a book's chunks.

    Embedded in small batches so peak memory stays bounded on 512 MB hosts
    regardless of book length. Each batch is committed as it is written, so
    chat can use the first passages while the rest are still indexing; on
    failure the caller deletes the book, which removes the partial rows.
    """
    from app.services.memory_guard import log_memory

    batch_size = settings.INDEX_BATCH_SIZE
    log_memory("index_chunks:start")

    conn = db.get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(db._sql("DELETE FROM book_chunks WHERE book_id = ?"), (book_id,))
        conn.commit()
        for start in range(0, len(chunks), batch_size):
            batch = chunks[start : start + batch_size]
            vectors = embed(batch)
            rows = [
                (
                    book_id,
                    start + i,
                    chunk_sections[start + i] if chunk_sections is not None else None,
                    text,
                    vectors[i],
                )
                for i, text in enumerate(batch)
            ]
            write_rows(cursor, rows)
            conn.commit()
            if on_progress:
                on_progress(min(start + batch_size, len(chunks)), len(chunks))
            del vectors, rows
            gc.collect()  # free ONNX intermediate buffers between batches
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    log_memory("index_chunks:done")


def _like_patterns(names: list[str]) -> list[str]:
    """ILIKE '%name%' patterns, with LIKE wildcards in the names escaped."""
    out = []
    for n in names:
        n = (n or "").strip()
        if len(n) >= 2:
            out.append("%" + n.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    return out


_STOP = frozenset("""the a an and or of to in on at for with is are was were be been being it its this that these
those you your yours i me my mine we our us he him his she her they them their what why how when where who whom
which do did does done have has had not no yes can could would should will shall may might must about from as by
into than then there here so if but just very really tell said say says also ever never more most some any all
one two out up down over again what's don't didn't""".split())
RRF_K = 60  # reciprocal rank fusion constant (the usual value)


def _keywords(text: str) -> list[str]:
    """Content words of a question, for the keyword half of hybrid search."""
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return list(dict.fromkeys(w for w in words if len(w) >= 3 and w not in _STOP))[:12]


def _fuse(*ranked: list[str]) -> list[str]:
    """Reciprocal rank fusion: passages ranked well by either search come first."""
    score: dict[str, float] = {}
    for lst in ranked:
        for rank, doc in enumerate(lst):
            score[doc] = score.get(doc, 0.0) + 1.0 / (RRF_K + rank + 1)
    return sorted(score, key=lambda d: -score[d])


def _search(cursor, book_id: str, query_vec: np.ndarray, top_k: int, names: list[str] | None,
            sections: list[int] | None = None, max_section: int | None = None,
            keywords: list[str] | None = None) -> list[str]:
    """Top chunks for a question: semantic similarity fused with keyword match
    (names, places and dates that embeddings blur). With names, only chunks
    mentioning one of them; with sections, only chunks from those chapters;
    with max_section, only chunks up to that chapter (spoiler limit)."""
    if db.is_postgres():
        where, params = "book_id = %s", [book_id]
        if max_section is not None:
            where += " AND section <= %s"
            params.append(max_section)
        if sections:
            where += " AND section = ANY(%s)"
            params.append(list(sections))
        if names is not None:
            patterns = _like_patterns(names)
            if not patterns:
                return []
            where += " AND content ILIKE ANY(%s)"
            params.append(patterns)
        cursor.execute(
            f"SELECT content FROM book_chunks WHERE {where} ORDER BY embedding <=> %s::vector LIMIT %s",
            (*params, vector_literal(query_vec), top_k),
        )
        semantic = [r["content"] for r in cursor.fetchall()]
        if not keywords:
            return semantic
        tsquery = " | ".join(keywords)
        try:
            cursor.execute(
                f"""SELECT content FROM book_chunks WHERE {where} AND tsv @@ to_tsquery('english', %s)
                    ORDER BY ts_rank_cd(tsv, to_tsquery('english', %s)) DESC LIMIT %s""",
                (*params, tsquery, tsquery, top_k),
            )
            lexical = [r["content"] for r in cursor.fetchall()]
        except Exception as exc:  # no tsv column yet: semantic only
            cursor.connection.rollback()
            logger.debug("Keyword search unavailable: %s", exc)
            return semantic
        return _fuse(semantic, lexical)[:top_k]

    cursor.execute("SELECT content, section, embedding FROM book_chunks WHERE book_id = ?", (book_id,))
    rows = cursor.fetchall()
    if max_section is not None:
        rows = [r for r in rows if r["section"] is not None and r["section"] <= max_section]
    if sections:
        wanted = set(sections)
        rows = [r for r in rows if r["section"] in wanted]
    if names is not None:
        lowered = [n.strip().lower() for n in names if n and len(n.strip()) >= 2]
        rows = [r for r in rows if any(n in r["content"].lower() for n in lowered)]
    if not rows:
        return []
    matrix = np.stack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows])
    q = query_vec / (np.linalg.norm(query_vec) or 1.0)
    scores = matrix @ q / np.maximum(np.linalg.norm(matrix, axis=1), 1e-12)
    semantic = [rows[i]["content"] for i in np.argsort(-scores)[:top_k]]
    if not keywords:
        return semantic
    hits = []
    for r in rows:
        words = set(re.findall(r"[a-z0-9]+", r["content"].lower()))
        n = sum(1 for k in keywords if k in words)
        if n:
            hits.append((n, r["content"]))
    lexical = [c for _, c in sorted(hits, key=lambda t: -t[0])[:top_k]]
    return _fuse(semantic, lexical)[:top_k]


def query_for_character(
    book_id: str,
    names: list[str],
    query_text: str,
    top_k: int = None,
    sections: list[int] | None = None,
    max_section: int | None = None,
) -> list[str]:
    """names: the character's name and aliases. sections: the chapters they
    appear in; searched first, so an anthology hero's answers come from their
    own chapter rather than from another hero's with a similar scene.
    max_section: never return passages after this chapter (spoiler limit).

    Passes, widest last, until enough passages are found: their chapters and
    their names -> their names anywhere -> plain similarity."""
    top_k = top_k or settings.RETRIEVAL_TOP_K
    query_vec = embed([query_text])[0]
    keywords = _keywords(query_text)
    enough = max(2, top_k // 2)
    if max_section is not None and sections:
        sections = [s for s in sections if s <= max_section] or None
    passes = ([(names, sections)] if sections else []) + [(names, None), (None, None)]

    combined: list[str] = []
    conn = db.get_db_connection()  # one connection for every pass: setup dominates on remote Postgres
    try:
        cursor = conn.cursor()
        for i, (n, secs) in enumerate(passes):
            found = _search(cursor, book_id, query_vec, top_k, n, secs, max_section, keywords)
            combined += [d for d in found if d not in combined]
            if i == 0 and len(combined) >= enough:
                break
            if len(combined) >= top_k:
                break
    finally:
        conn.close()

    if not combined:
        logger.warning("Book %s has no indexed passages; chat runs on the profile alone", book_id)
    return combined[:top_k]


def count_chunks(book_id: str) -> int:
    conn = db.get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(db._sql("SELECT COUNT(*) AS n FROM book_chunks WHERE book_id = ?"), (book_id,))
        return int(dict(cursor.fetchone())["n"])
    finally:
        conn.close()
