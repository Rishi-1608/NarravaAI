"""
Chroma-backed vector store for novel chunks.

Each chunk is tagged with a boolean metadata flag per character
(e.g. "mentions_eleanor_hart": True) at insert time, so retrieval for a
given character can prefer chunks that actually mention them, falling
back to plain semantic similarity if that filter returns too little.

Embeddings: fastembed (local, free, no extra API calls needed beyond Groq
for the LLM itself). fastembed runs the same MiniLM model via ONNX
Runtime instead of PyTorch, which avoids pulling in torch as a
dependency - that alone saves several hundred MB of RAM, which matters
on memory-constrained hosts (e.g. Render's 512MB free/starter tier).

**Memory optimisations (new)**:
- chromadb is imported *lazily* inside ``_get_client()`` so the ~60-80 MB
  overhead is only paid when the first collection is actually accessed.
- Batch size is read from ``settings.INDEX_BATCH_SIZE`` (default 32,
  down from the previous hard-coded 64).
- ``gc.collect()`` runs between embedding batches to release ONNX
  intermediate buffers promptly.
"""
import gc
import logging
from functools import lru_cache

from app.core.config import settings

logger = logging.getLogger(__name__)


@lru_cache
def _get_embedder():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=f"sentence-transformers/{settings.EMBEDDING_MODEL}")


# Lazy-loaded types — only resolved when the first collection is accessed.
_EmbeddingFunction = None  # chromadb.api.types.EmbeddingFunction
_Documents = None          # chromadb.api.types.Documents
_Embeddings = None         # chromadb.api.types.Embeddings


def _ensure_chroma_types():
    """Import chromadb types once and cache them at module level."""
    global _EmbeddingFunction, _Documents, _Embeddings
    if _EmbeddingFunction is None:
        from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
        _EmbeddingFunction = EmbeddingFunction
        _Documents = Documents
        _Embeddings = Embeddings


class SentenceTransformerEmbeddingFunction:
    """Adapts fastembed to Chroma's EmbeddingFunction interface.

    Name kept as-is (rather than renamed to e.g. FastEmbedEmbeddingFunction)
    since Chroma persists this name in existing collection metadata -
    renaming it would make previously-indexed collections unloadable.

    Because chromadb is lazy-imported, we don't inherit from
    ``EmbeddingFunction[Documents]`` at class-definition time.  Instead we
    implement the full duck-type interface that ChromaDB expects:
    ``__call__``, ``embed_query``, ``embed_documents``, ``name``,
    ``get_config``, and ``build_from_config``.
    """

    def __call__(self, input):
        model = _get_embedder()
        return [vec.tolist() for vec in model.embed(list(input))]

    def embed_documents(self, input) -> list[list[float]]:
        """Embed a batch of documents — called by ChromaDB on collection.add()."""
        return self.__call__(input)

    def embed_query(self, input) -> list[float] | list[list[float]]:
        """Embed queries — called by ChromaDB on collection.query().

        Handles both list of query strings (what ChromaDB query passes) and
        a single query string dynamically.
        """
        if isinstance(input, str):
            return self.__call__([input])[0]
        return self.__call__(input)

    @staticmethod
    def name() -> str:
        return "SentenceTransformerEmbeddingFunction"

    def get_config(self) -> dict:
        return {}

    @staticmethod
    def build_from_config(config: dict) -> "SentenceTransformerEmbeddingFunction":
        return SentenceTransformerEmbeddingFunction()


_chroma_client = None


def _get_client():
    global _chroma_client
    if _chroma_client is None:
        import chromadb
        _chroma_client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)
    return _chroma_client


def _collection_name(book_id: str) -> str:
    return f"book_{book_id}"


def get_or_create_collection(book_id: str):
    client = _get_client()
    return client.get_or_create_collection(
        name=_collection_name(book_id),
        embedding_function=SentenceTransformerEmbeddingFunction(),
    )


def delete_collection(book_id: str) -> None:
    """Delete a book's Chroma collection to free disk + memory.

    Called by ``store._evict_oldest_book()`` during LRU eviction.
    Best-effort — silently ignores errors if the collection doesn't exist.
    """
    try:
        client = _get_client()
        client.delete_collection(name=_collection_name(book_id))
        logger.info("Deleted Chroma collection for book %s", book_id)
    except Exception as exc:
        logger.debug("Could not delete Chroma collection for %s: %s", book_id, exc)


def index_chunks(
    book_id: str,
    chunks: list[str],
    character_names: dict[str, list[str]],
) -> None:
    """character_names: {character_id: [name, alias1, alias2, ...]}

    Indexed in small batches rather than all at once - a full novel can be
    thousands of chunks, and embedding + adding them in a single batch
    holds the whole book's text and embeddings in memory simultaneously.
    On memory-constrained hosts (e.g. Render's 512MB tier) that single
    giant batch is enough to get the process OOM-killed. Batching keeps
    peak memory bounded regardless of book length.
    """
    from app.services.memory_guard import log_memory

    batch_size = settings.INDEX_BATCH_SIZE
    collection = get_or_create_collection(book_id)

    log_memory("index_chunks:start")

    for batch_start in range(0, len(chunks), batch_size):
        batch_chunks = chunks[batch_start : batch_start + batch_size]

        ids = [f"{book_id}_chunk_{batch_start + i}" for i in range(len(batch_chunks))]
        metadatas = []
        for i, chunk in enumerate(batch_chunks):
            lower_chunk = chunk.lower()
            meta = {"chunk_index": batch_start + i}
            for char_id, names in character_names.items():
                mentioned = any(name.lower() in lower_chunk for name in names if name)
                meta[f"mentions_{char_id}"] = mentioned
            metadatas.append(meta)

        collection.add(ids=ids, documents=batch_chunks, metadatas=metadatas)

        # Free ONNX intermediate buffers between batches
        gc.collect()

    log_memory("index_chunks:done")


def query_for_character(
    book_id: str,
    character_id: str,
    query_text: str,
    top_k: int = None,
) -> list[str]:
    top_k = top_k or settings.RETRIEVAL_TOP_K
    collection = get_or_create_collection(book_id)

    # First pass: prefer chunks that actually mention this character
    filtered = collection.query(
        query_texts=[query_text],
        n_results=top_k,
        where={f"mentions_{character_id}": True},
    )
    docs = filtered.get("documents", [[]])[0]

    if len(docs) >= max(2, top_k // 2):
        return docs

    # Fallback: plain semantic search, no character filter, topped up
    unfiltered = collection.query(query_texts=[query_text], n_results=top_k)
    unfiltered_docs = unfiltered.get("documents", [[]])[0]

    combined = docs + [d for d in unfiltered_docs if d not in docs]
    return combined[:top_k]