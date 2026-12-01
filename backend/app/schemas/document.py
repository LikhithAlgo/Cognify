from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class DocumentChunk(BaseModel):
    """Represents a single text chunk with traceable source and page metadata."""

    chunk_id: str
    document_id: str
    document_name: str
    page_number: int
    chunk_index: int
    content: str
    char_count: int


class DocumentResponse(BaseModel):
    """Public metadata representation of a stored document."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    file_size: int
    total_pages: int
    chunk_count: int
    summary: Optional[str] = None
    status: str
    created_at: datetime


class DocumentUploadItemResult(BaseModel):
    """Per-file outcome returned for single or batch PDF uploads."""

    filename: str
    status: str  # "uploaded" | "duplicate" | "failed"
    document: Optional[DocumentResponse] = None
    error: Optional[str] = None


class DocumentUploadResponse(BaseModel):
    """Aggregated response for POST /api/v1/documents/upload."""

    uploaded_count: int
    failed_count: int
    results: List[DocumentUploadItemResult]


class DocumentListResponse(BaseModel):
    """Paginated document listing response."""

    total: int
    skip: int
    limit: int
    documents: List[DocumentResponse]


class DocumentDeleteResponse(BaseModel):
    """Response returned after deleting a document."""

    deleted: bool
    id: str
    message: str


class DocumentSummaryResponse(BaseModel):
    """Response returned for on-demand document summarization."""

    document_id: str
    filename: str
    summary: str
    cached: bool = False
