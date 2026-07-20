"""
Chroma-backed vector store for novel chunks.

Each chunk is tagged with a boolean metadata flag per character
(e.g. "mentions_eleanor_hart": True) at insert time, so retrieval for a
given character can prefer chunks that actually mention them, falling
back to plain semantic similarity if that filter returns too little.

Embeddings: sentence-transformers (local, free, no extra API calls needed
beyond Groq for the LLM itself). Imported lazily so the rest of the API
can still boot/be explored in environments where the model isn't
downloaded yet.
"""
from functools import lru_cache

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from app.core.config import settings


@lru_cache
def _get_embedder():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(settings.EMBEDDING_MODEL)


class SentenceTransformerEmbeddingFunction(EmbeddingFunction[Documents]):
    """Adapts sentence-transformers to Chroma's EmbeddingFunction interface."""

    def __call__(self, input: Documents) -> Embeddings:
        model = _get_embedder()
        return model.encode(list(input), convert_to_numpy=True).tolist()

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


def index_chunks(
    book_id: str,
    chunks: list[str],
    character_names: dict[str, list[str]],
) -> None:
    """character_names: {character_id: [name, alias1, alias2, ...]}"""
    collection = get_or_create_collection(book_id)

    ids = [f"{book_id}_chunk_{i}" for i in range(len(chunks))]
    metadatas = []
    for i, chunk in enumerate(chunks):
        lower_chunk = chunk.lower()
        meta = {"chunk_index": i}
        for char_id, names in character_names.items():
            mentioned = any(name.lower() in lower_chunk for name in names if name)
            meta[f"mentions_{char_id}"] = mentioned
        metadatas.append(meta)

    collection.add(ids=ids, documents=chunks, metadatas=metadatas)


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
