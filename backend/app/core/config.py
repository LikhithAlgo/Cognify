import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve backend root directory (d:\Project\Cognify\backend)
BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
IS_VERCEL = bool(os.environ.get("VERCEL"))
VERCEL_TMP_DATA = Path("/tmp/cognify")


class Settings(BaseSettings):
    """Centralized application configuration loaded from environment variables."""

    APP_NAME: str = "Cognify"
    APP_VERSION: str = "1.0.0"
    DATABASE_URL: str = "sqlite:///./data/cognify.db"
    FRONTEND_ORIGIN: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Phase 2: Document upload and processing settings
    UPLOAD_DIR: str = "./data/uploads"
    MAX_FILE_SIZE_MB: int = 20
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200

    # Phase 3: Embeddings, ChromaDB, and Groq RAG settings
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-mpnet-base-v2"
    CHROMA_DIR: str = "./data/chroma"
    CHROMA_COLLECTION_NAME: str = "cognify_document_chunks"
    GROQ_API_KEY: str = ""
    GROQ_MODEL_NAME: str = "openai/gpt-oss-20b"
    RAG_TOP_K: int = 5
    RAG_CANDIDATE_K: int = 12
    RAG_FINAL_K: int = 6
    RAG_MAX_DISTANCE: float = 0.92
    RAG_MAX_CONTEXT_CHARS: int = 14000
    RAG_SUMMARY_BATCH_CHARS: int = 10000

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins(self) -> List[str]:
        """Parse comma-separated FRONTEND_ORIGIN values and Vercel deployment URLs."""
        origins = [
            origin.strip()
            for origin in self.FRONTEND_ORIGIN.split(",")
            if origin.strip()
        ]
        for env_key in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
            host = os.environ.get(env_key, "").strip()
            if host:
                url = host if host.startswith("http") else f"https://{host}"
                if url not in origins:
                    origins.append(url)
        return origins

    @property
    def upload_dir_path(self) -> Path:
        """Resolve and ensure the upload directory exists (uses /tmp on Vercel)."""
        if IS_VERCEL and self.UPLOAD_DIR.startswith("./"):
            path = (VERCEL_TMP_DATA / "uploads").resolve()
        else:
            path = Path(self.UPLOAD_DIR)
            if not path.is_absolute():
                path = (BACKEND_DIR / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def chroma_dir_path(self) -> Path:
        """Resolve and ensure the ChromaDB persistent directory exists (uses /tmp on Vercel)."""
        if IS_VERCEL and self.CHROMA_DIR.startswith("./"):
            path = (VERCEL_TMP_DATA / "chroma").resolve()
        else:
            path = Path(self.CHROMA_DIR)
            if not path.is_absolute():
                path = (BACKEND_DIR / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def max_file_size_bytes(self) -> int:
        """Convert MAX_FILE_SIZE_MB to bytes."""
        return self.MAX_FILE_SIZE_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so .env is parsed once per process."""
    return Settings()
