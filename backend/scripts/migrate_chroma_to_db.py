"""
One-off: copy passages from the old on-disk Chroma store into book_chunks.

Reuses the stored embeddings (no re-embedding). Skips collections whose book
no longer exists and books that already have passages, so it is safe to
re-run. Needs chromadb, which is no longer in requirements.txt:

    pip install chromadb==1.5.9
    python -m scripts.migrate_chroma_to_db            # from backend/
    python -m scripts.migrate_chroma_to_db --dry-run
"""
import argparse
import sys

from app.core.config import settings
from app.services import db, vector_store

BATCH = 200


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    import chromadb

    db.init_db()
    client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)

    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, title FROM books")
    books = {dict(r)["id"]: dict(r)["title"] for r in cursor.fetchall()}
    conn.close()

    migrated = 0
    for col in client.list_collections():
        book_id = col.name.removeprefix("book_")
        if book_id not in books:
            print(f"skip {col.name}: no such book in the database")
            continue
        if vector_store.count_chunks(book_id):
            print(f"skip {book_id} ({books[book_id]}): already has passages")
            continue

        data = client.get_collection(col.name).get(include=["documents", "metadatas", "embeddings"])
        rows = []
        for cid, doc, meta, emb in zip(data["ids"], data["documents"], data["metadatas"], data["embeddings"]):
            if len(emb) != settings.EMBEDDING_DIM:
                print(f"abort {book_id}: embedding size {len(emb)} != {settings.EMBEDDING_DIM}")
                rows = []
                break
            meta = meta or {}
            idx = meta.get("chunk_index", int(cid.rsplit("_", 1)[-1]))
            rows.append((book_id, idx, meta.get("section"), doc, emb))
        if not rows:
            continue

        print(f"{'would copy' if args.dry_run else 'copy'} {book_id} ({books[book_id]}): {len(rows)} passages")
        if args.dry_run:
            continue
        conn = db.get_db_connection()
        try:
            cursor = conn.cursor()
            rows.sort(key=lambda r: r[1])
            for i in range(0, len(rows), BATCH):
                vector_store.write_rows(cursor, rows[i : i + BATCH])
            conn.commit()
            migrated += 1
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    missing = [b for b in books if not vector_store.count_chunks(b)]
    print(f"\nmigrated {migrated} book(s)")
    if missing:
        print("books with no passages (re-upload these):")
        for b in missing:
            print(f"  {b}  {books[b]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
