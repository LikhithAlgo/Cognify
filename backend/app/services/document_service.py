import logging
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

from fastapi import UploadFile, status
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    compute_sha256,
    sanitize_filename,
    validate_file_size,
    validate_pdf_extension_and_mime,
    validate_pdf_magic_bytes,
)
from app.models.document import Document
from app.schemas.document import DocumentChunk
from app.services.embedding_service import EmbeddingServiceError, embed_texts
from app.services.vector_service import (
    VectorServiceError,
    add_document_chunks,
    delete_document_vectors,
)

logger = logging.getLogger("cognify.document_service")


class DocumentServiceError(Exception):
    """Base exception for document processing and management errors."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class DuplicateDocumentError(DocumentServiceError):
    """Raised when an uploaded PDF matches an existing document's SHA-256 hash."""

    def __init__(self, message: str):
        super().__init__(message, status_code=status.HTTP_409_CONFLICT)


class DocumentNotFoundError(DocumentServiceError):
    """Raised when a requested document ID does not exist."""

    def __init__(self, document_id: str):
        super().__init__(
            f"Document '{document_id}' not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )


@dataclass
class ExtractedPage:
    """Extracted text content for a single PDF page."""

    page_number: int
    text: str


def extract_pages_from_pdf(file_path: Path) -> Tuple[int, List[ExtractedPage]]:
    """
    Extract text page-by-page using PyPDF while preserving page numbers.

    Returns:
        Tuple of (total_pages, list_of_non_empty_ExtractedPage).
    """
    try:
        reader = PdfReader(str(file_path))
        if reader.is_encrypted:
            raise DocumentServiceError(
                f"PDF '{file_path.name}' is encrypted and cannot be processed."
            )
        total_pages = len(reader.pages)
    except DocumentServiceError:
        raise
    except (PdfReadError, Exception) as exc:
        raise DocumentServiceError(
            f"Corrupted or unreadable PDF '{file_path.name}': {exc}"
        ) from exc

    if total_pages == 0:
        raise DocumentServiceError(
            f"PDF '{file_path.name}' contains 0 pages."
        )

    extracted_pages: List[ExtractedPage] = []
    for page_num, page in enumerate(reader.pages, start=1):
        try:
            raw_text = page.extract_text() or ""
        except Exception as exc:
            logger.warning(
                "Failed extracting text on page %d of %s: %s",
                page_num,
                file_path.name,
                exc,
            )
            raw_text = ""

        cleaned_text = raw_text.strip()
        if cleaned_text:
            extracted_pages.append(
                ExtractedPage(page_number=page_num, text=cleaned_text)
            )

    if not extracted_pages:
        raise DocumentServiceError(
            f"PDF '{file_path.name}' contains no extractable text (empty or scanned PDF)."
        )

    return total_pages, extracted_pages


def chunk_pages(
    document_id: str,
    document_name: str,
    pages: List[ExtractedPage],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> List[DocumentChunk]:
    """
    Split extracted pages into overlapping chunks while preserving page numbers
    and source document metadata for future citations.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: List[DocumentChunk] = []
    chunk_index = 0

    for page in pages:
        page_splits = splitter.split_text(page.text)
        for text_segment in page_splits:
            segment = text_segment.strip()
            if not segment:
                continue
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{document_id}_chunk_{chunk_index}",
                    document_id=document_id,
                    document_name=document_name,
                    page_number=page.page_number,
                    chunk_index=chunk_index,
                    content=segment,
                    char_count=len(segment),
                )
            )
            chunk_index += 1

    return chunks


async def ingest_pdf_file(
    db: Session,
    upload_file: UploadFile,
    settings: Settings,
) -> Tuple[Document, List[DocumentChunk]]:
    """
    Validate, deduplicate, save, extract, chunk, and persist a single PDF upload.
    """
    original_name = upload_file.filename or "document.pdf"
    validate_pdf_extension_and_mime(original_name, upload_file.content_type)

    content = await upload_file.read()
    validate_file_size(len(content), settings.max_file_size_bytes, original_name)
    validate_pdf_magic_bytes(content, original_name)

    safe_name = sanitize_filename(original_name)
    file_hash = compute_sha256(content)

    existing_doc = db.query(Document).filter(Document.file_hash == file_hash).first()
    if existing_doc is not None:
        raise DuplicateDocumentError(
            f"Duplicate file: '{safe_name}' has already been uploaded as '{existing_doc.filename}'."
        )

    doc_id = str(uuid.uuid4())
    stored_filename = f"{doc_id}_{safe_name}"
    target_path = (settings.upload_dir_path / stored_filename).resolve()

    # Defense-in-depth: ensure target_path stays inside upload_dir_path
    if settings.upload_dir_path not in target_path.parents:
        raise DocumentServiceError("Invalid upload destination path.")

    document = Document(
        id=doc_id,
        filename=safe_name,
        file_path=str(target_path),
        file_hash=file_hash,
        file_size=len(content),
        total_pages=0,
        chunk_count=0,
        summary=None,
        status="processing",
    )

    try:
        target_path.write_bytes(content)
        db.add(document)
        db.commit()
        db.refresh(document)

        total_pages, extracted_pages = extract_pages_from_pdf(target_path)
        chunks = chunk_pages(
            document_id=doc_id,
            document_name=safe_name,
            pages=extracted_pages,
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
        )

        if not chunks:
            raise DocumentServiceError(
                f"Failed to generate text chunks from '{safe_name}'."
            )

        # Phase 3: Generate local embeddings and index chunks in ChromaDB
        embeddings = embed_texts([chunk.content for chunk in chunks])
        add_document_chunks(chunks=chunks, embeddings=embeddings)

        document.total_pages = total_pages
        document.chunk_count = len(chunks)
        document.status = "ready"
        db.commit()
        db.refresh(document)

        return document, chunks

    except (EmbeddingServiceError, VectorServiceError) as exc:
        db.rollback()
        _cleanup_failed_ingestion(db, doc_id, target_path)
        raise DocumentServiceError(exc.message, status_code=exc.status_code) from exc
    except DocumentServiceError:
        db.rollback()
        _cleanup_failed_ingestion(db, doc_id, target_path)
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        _cleanup_failed_ingestion(db, doc_id, target_path)
        logger.exception("Database error while ingesting '%s': %s", safe_name, exc)
        raise DocumentServiceError(
            "Database error occurred while saving document metadata.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc
    except Exception as exc:
        db.rollback()
        _cleanup_failed_ingestion(db, doc_id, target_path)
        logger.exception("Unexpected error while ingesting '%s': %s", safe_name, exc)
        raise DocumentServiceError(
            f"Unexpected error processing '{safe_name}'.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def _cleanup_failed_ingestion(db: Session, doc_id: str, file_path: Path) -> None:
    """Remove partial vectors, DB record, and stored PDF file when ingestion fails."""
    try:
        delete_document_vectors(doc_id)
    except Exception as exc:
        logger.warning("Failed to clean up ChromaDB vectors for '%s': %s", doc_id, exc)

    try:
        existing = db.query(Document).filter(Document.id == doc_id).first()
        if existing is not None:
            db.delete(existing)
            db.commit()
    except SQLAlchemyError:
        db.rollback()

    try:
        file_path.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("Failed to remove temporary file '%s': %s", file_path, exc)


def list_documents(
    db: Session, skip: int = 0, limit: int = 20
) -> Tuple[int, List[Document]]:
    """Return total document count and paginated Document records ordered newest first."""
    total = db.query(func.count(Document.id)).scalar() or 0
    documents = (
        db.query(Document)
        .order_by(Document.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return total, documents


def delete_document(db: Session, document_id: str) -> None:
    """
    Delete a document's stored PDF file and SQLite metadata record.
    Designed with a clean extension point for Phase 3 vector deletion.
    """
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        raise DocumentNotFoundError(document_id)

    file_path = Path(document.file_path)

    # Delete associated vectors from ChromaDB first
    try:
        delete_document_vectors(document_id)
    except VectorServiceError as exc:
        raise DocumentServiceError(exc.message, status_code=exc.status_code) from exc

    try:
        db.delete(document)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error deleting document '%s': %s", document_id, exc)
        raise DocumentServiceError(
            "Database error occurred while deleting document.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc

    try:
        file_path.unlink(missing_ok=True)
    except OSError as exc:
        logger.warning(
            "Document '%s' deleted from DB, but failed to delete file '%s': %s",
            document_id,
            file_path,
            exc,
        )


def get_document_file(
    db: Session, document_id: str, settings: Settings
) -> Tuple[Path, str]:
    """
    Safely resolve a stored PDF file path for inline preview without exposing
    filesystem paths to clients.
    """
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        raise DocumentNotFoundError(document_id)

    file_path = Path(document.file_path).resolve()
    if settings.upload_dir_path not in file_path.parents or not file_path.is_file():
        raise DocumentServiceError(
            f"Stored PDF file for document '{document_id}' is unavailable.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    return file_path, document.filename
