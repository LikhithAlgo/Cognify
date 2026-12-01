import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from fastapi import status

from app.core.config import get_settings
from app.schemas.document import DocumentChunk

if TYPE_CHECKING:
    import chromadb
    from chromadb.api.models.Collection import Collection

logger = logging.getLogger("cognify.vector_service")


class VectorServiceError(Exception):
    """Raised when ChromaDB persistence, indexing, or retrieval fails."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
    ):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


@dataclass
class RetrievedChunk:
    """Single retrieved chunk returned from ChromaDB similarity search."""

    chunk_id: str
    document_id: str
    filename: str
    page_number: int
    content: str
    distance: float
    similarity_score: float
    chunk_index: int = 0


@lru_cache(maxsize=1)
def _get_chroma_client(chroma_path: str) -> "chromadb.PersistentClient":
    """Create and cache a persistent ChromaDB client."""
    try:
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        logger.info("Initializing ChromaDB PersistentClient at '%s'...", chroma_path)
        return chromadb.PersistentClient(
            path=chroma_path,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    except Exception as exc:
        logger.exception("Failed to initialize ChromaDB PersistentClient: %s", exc)
        raise VectorServiceError(
            f"Failed to initialize persistent vector store: {exc}"
        ) from exc


def get_collection() -> "Collection":
    """Retrieve or create the Cognify ChromaDB collection with cosine distance."""
    settings = get_settings()
    client = _get_chroma_client(str(settings.chroma_dir_path))
    try:
        return client.get_or_create_collection(
            name=settings.CHROMA_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    except Exception as exc:
        logger.exception("Failed to get or create ChromaDB collection: %s", exc)
        raise VectorServiceError(
            f"Failed to access vector collection '{settings.CHROMA_COLLECTION_NAME}': {exc}"
        ) from exc


def add_document_chunks(
    chunks: List[DocumentChunk], embeddings: List[List[float]]
) -> None:
    """Persist document chunks, embeddings, and source metadata in ChromaDB."""
    if not chunks:
        return

    if len(chunks) != len(embeddings):
        raise VectorServiceError(
            "Mismatch between chunk count and embedding count during indexing."
        )

    collection = get_collection()
    ids = [chunk.chunk_id for chunk in chunks]
    documents = [chunk.content for chunk in chunks]
    metadatas: List[Dict[str, Any]] = [
        {
            "document_id": str(chunk.document_id),
            "filename": str(chunk.document_name),
            "page_number": int(chunk.page_number),
            "chunk_id": str(chunk.chunk_id),
            "chunk_index": int(chunk.chunk_index),
        }
        for chunk in chunks
    ]

    try:
        collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
    except Exception as exc:
        logger.exception("Failed adding chunks to ChromaDB: %s", exc)
        raise VectorServiceError(
            f"Failed to store document vectors in ChromaDB: {exc}"
        ) from exc


def search_similar_chunks(
    query_embedding: List[float],
    top_k: int = 5,
    document_ids: Optional[List[str]] = None,
) -> List[RetrievedChunk]:
    """
    Query ChromaDB for the top-k most similar chunks using cosine distance,
    optionally restricted to specific document IDs.
    """
    collection = get_collection()

    try:
        total_count = collection.count()
        if total_count == 0:
            return []

        query_kwargs: Dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": min(top_k, total_count),
            "include": ["documents", "metadatas", "distances"],
        }
        if document_ids:
            query_kwargs["where"] = {"document_id": {"$in": document_ids}}

        raw_results = collection.query(**query_kwargs)
    except Exception as exc:
        logger.exception("ChromaDB similarity search failed: %s", exc)
        raise VectorServiceError(
            f"Vector similarity search failed: {exc}"
        ) from exc

    ids_list = (raw_results.get("ids") or [[]])[0]
    docs_list = (raw_results.get("documents") or [[]])[0]
    metas_list = (raw_results.get("metadatas") or [[]])[0]
    dists_list = (raw_results.get("distances") or [[]])[0]

    retrieved: List[RetrievedChunk] = []
    for chunk_id, text, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
        if not text or not meta:
            continue
        distance_val = float(dist)
        similarity_val = round(max(0.0, 1.0 - distance_val), 4)
        retrieved.append(
            RetrievedChunk(
                chunk_id=str(meta.get("chunk_id", chunk_id)),
                document_id=str(meta.get("document_id", "")),
                filename=str(meta.get("filename", "Unknown")),
                page_number=int(meta.get("page_number", 0)),
                content=str(text),
                distance=distance_val,
                similarity_score=similarity_val,
                chunk_index=int(meta.get("chunk_index", 0)),
            )
        )

    return retrieved


def get_all_document_chunks(document_ids: List[str]) -> List[RetrievedChunk]:
    """
    Retrieve all indexed chunks for the given document IDs in sequential
    (document_id, page_number, chunk_index) order for document-wide summarization.
    """
    if not document_ids:
        return []

    collection = get_collection()
    try:
        raw_results = collection.get(
            where={"document_id": {"$in": document_ids}},
            include=["documents", "metadatas"],
        )
    except Exception as exc:
        logger.exception("Failed retrieving all chunks for documents: %s", exc)
        raise VectorServiceError(
            f"Failed to retrieve document chunks from ChromaDB: {exc}"
        ) from exc

    ids_list = raw_results.get("ids") or []
    docs_list = raw_results.get("documents") or []
    metas_list = raw_results.get("metadatas") or []

    chunks: List[RetrievedChunk] = []
    for chunk_id, text, meta in zip(ids_list, docs_list, metas_list):
        if not text or not meta:
            continue
        chunks.append(
            RetrievedChunk(
                chunk_id=str(meta.get("chunk_id", chunk_id)),
                document_id=str(meta.get("document_id", "")),
                filename=str(meta.get("filename", "Unknown")),
                page_number=int(meta.get("page_number", 0)),
                content=str(text),
                distance=0.0,
                similarity_score=1.0,
                chunk_index=int(meta.get("chunk_index", 0)),
            )
        )

    chunks.sort(key=lambda c: (c.filename, c.document_id, c.page_number, c.chunk_index))
    return chunks


def delete_document_vectors(document_id: str) -> None:
    """Remove all ChromaDB vectors associated with a given document ID."""
    collection = get_collection()
    try:
        collection.delete(where={"document_id": document_id})
    except Exception as exc:
        logger.exception(
            "Failed deleting ChromaDB vectors for document '%s': %s", document_id, exc
        )
        raise VectorServiceError(
            f"Failed to delete vectors for document '{document_id}': {exc}"
        ) from exc


def get_document_vector_count(document_id: str) -> int:
    """Return the number of stored vectors for a given document ID."""
    collection = get_collection()
    try:
        result = collection.get(where={"document_id": document_id}, include=[])
        return len(result.get("ids") or [])
    except Exception as exc:
        logger.exception(
            "Failed counting vectors for document '%s': %s", document_id, exc
        )
        raise VectorServiceError(
            f"Failed to inspect stored vectors for document '{document_id}': {exc}"
        ) from exc
