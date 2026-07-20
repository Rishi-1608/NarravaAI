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
Imported lazily so the rest of the API can still boot/be explored in
environments where the model isn't downloaded yet.
"""
from functools import lru_cache

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

from app.core.config import settings


@lru_cache
def _get_embedder():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=f"sentence-transformers/{settings.EMBEDDING_MODEL}")


class SentenceTransformerEmbeddingFunction(EmbeddingFunction[Documents]):
    """Adapts fastembed to Chroma's EmbeddingFunction interface.

    Name kept as-is (rather than renamed to e.g. FastEmbedEmbeddingFunction)
    since Chroma persists this name in existing collection metadata -
    renaming it would make previously-indexed collections unloadable.
    """

    def __call__(self, input: Documents) -> Embeddings:
        model = _get_embedder()
        return [vec.tolist() for vec in model.embed(list(input))]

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


INDEX_BATCH_SIZE = 64  # chunks embedded/added per collection.add() call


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
    collection = get_or_create_collection(book_id)

    for batch_start in range(0, len(chunks), INDEX_BATCH_SIZE):
        batch_chunks = chunks[batch_start : batch_start + INDEX_BATCH_SIZE]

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