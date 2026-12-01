import logging
from functools import lru_cache
from typing import TYPE_CHECKING, List

from fastapi import status

from app.core.config import get_settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger("cognify.embedding_service")


class EmbeddingServiceError(Exception):
    """Raised when local embedding model loading or inference fails."""

    def __init__(
        self,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
    ):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


@lru_cache(maxsize=1)
def _get_embedding_model(model_name: str) -> "SentenceTransformer":
    """
    Load and cache the SentenceTransformer model once per process
    so requests do not repeatedly reload weights into memory.
    """
    try:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model '%s'...", model_name)
        try:
            model = SentenceTransformer(model_name, local_files_only=True)
        except Exception:
            model = SentenceTransformer(model_name)
        logger.info("Embedding model '%s' loaded successfully.", model_name)
        return model
    except Exception as exc:
        logger.exception("Failed to load embedding model '%s': %s", model_name, exc)
        raise EmbeddingServiceError(
            f"Failed to load embedding model '{model_name}': {exc}"
        ) from exc


def embed_texts(texts: List[str]) -> List[List[float]]:
    """
    Generate normalized 768-dimensional embeddings for a batch of document chunks.
    """
    if not texts:
        return []

    settings = get_settings()
    model = _get_embedding_model(settings.EMBEDDING_MODEL_NAME)

    try:
        vectors = model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [vec.tolist() for vec in vectors]
    except Exception as exc:
        logger.exception("Failed to generate chunk embeddings: %s", exc)
        raise EmbeddingServiceError(
            f"Failed to generate embeddings for document chunks: {exc}"
        ) from exc


def embed_query(query: str) -> List[float]:
    """
    Generate a 768-dimensional embedding for a user query using the same model
    used for document chunks.
    """
    cleaned_query = query.strip()
    if not cleaned_query:
        raise EmbeddingServiceError(
            "Query cannot be empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    settings = get_settings()
    model = _get_embedding_model(settings.EMBEDDING_MODEL_NAME)

    try:
        vector = model.encode(
            cleaned_query,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return vector.tolist()
    except Exception as exc:
        logger.exception("Failed to generate query embedding: %s", exc)
        raise EmbeddingServiceError(
            f"Failed to generate query embedding: {exc}"
        ) from exc
