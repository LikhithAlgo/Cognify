from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import FileValidationError
from app.schemas.document import (
    DocumentDeleteResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentSummaryResponse,
    DocumentUploadItemResult,
    DocumentUploadResponse,
)
from app.services.document_service import (
    DocumentNotFoundError,
    DocumentServiceError,
    DuplicateDocumentError,
    delete_document,
    get_document_file,
    ingest_pdf_file,
    list_documents,
)
from app.services.rag_service import RAGServiceError, generate_document_summary

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and Process PDF Documents",
)
async def upload_documents(
    response: Response,
    files: List[UploadFile] = File(..., description="One or more PDF files to upload"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentUploadResponse:
    """
    Upload one or multiple PDFs, validate each file, extract text page-by-page,
    split into overlapping chunks, and store document metadata in SQLite.
    """
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No files were provided.",
        )

    results: List[DocumentUploadItemResult] = []
    uploaded_count = 0
    failed_count = 0
    last_error_status = status.HTTP_400_BAD_REQUEST
    last_error_message = "Document upload failed."

    for upload_file in files:
        filename = upload_file.filename or "document.pdf"
        try:
            document, _chunks = await ingest_pdf_file(db, upload_file, settings)
            results.append(
                DocumentUploadItemResult(
                    filename=filename,
                    status="uploaded",
                    document=DocumentResponse.model_validate(document),
                )
            )
            uploaded_count += 1
        except DuplicateDocumentError as exc:
            failed_count += 1
            last_error_status = exc.status_code
            last_error_message = exc.message
            results.append(
                DocumentUploadItemResult(
                    filename=filename,
                    status="duplicate",
                    error=exc.message,
                )
            )
        except (FileValidationError, DocumentServiceError) as exc:
            failed_count += 1
            last_error_status = exc.status_code
            last_error_message = exc.message
            results.append(
                DocumentUploadItemResult(
                    filename=filename,
                    status="failed",
                    error=exc.message,
                )
            )

    # If every file in the request failed, raise a clear HTTP 4xx/5xx error
    if uploaded_count == 0:
        if len(files) == 1:
            raise HTTPException(
                status_code=last_error_status,
                detail=last_error_message,
            )
        raise HTTPException(
            status_code=last_error_status,
            detail={
                "message": "All uploaded documents failed processing.",
                "results": [r.model_dump() for r in results],
            },
        )

    # Partial success in a multi-file upload -> 207 Multi-Status
    if failed_count > 0:
        response.status_code = status.HTTP_207_MULTI_STATUS

    return DocumentUploadResponse(
        uploaded_count=uploaded_count,
        failed_count=failed_count,
        results=results,
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List Uploaded Documents",
)
async def get_documents(
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(20, ge=1, le=100, description="Maximum records to return"),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """Return paginated metadata for uploaded documents."""
    total, documents = list_documents(db, skip=skip, limit=limit)
    return DocumentListResponse(
        total=total,
        skip=skip,
        limit=limit,
        documents=[DocumentResponse.model_validate(doc) for doc in documents],
    )


@router.delete(
    "/{document_id}",
    response_model=DocumentDeleteResponse,
    summary="Delete a Document",
)
async def remove_document(
    document_id: str,
    db: Session = Depends(get_db),
) -> DocumentDeleteResponse:
    """Delete a document's SQLite record and stored PDF file."""
    try:
        delete_document(db, document_id)
    except DocumentNotFoundError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except DocumentServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return DocumentDeleteResponse(
        deleted=True,
        id=document_id,
        message="Document and associated file deleted successfully.",
    )


@router.get(
    "/{document_id}/preview",
    summary="Preview Uploaded PDF Document",
    responses={200: {"content": {"application/pdf": {}}}},
)
async def preview_document(
    document_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Stream the stored PDF inline for browser preview without exposing disk paths."""
    try:
        file_path, filename = get_document_file(db, document_id, settings)
    except (DocumentNotFoundError, DocumentServiceError) as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get Single Document Details",
)
async def get_document_detail(
    document_id: str,
    db: Session = Depends(get_db),
) -> DocumentResponse:
    """Return metadata and cached summary for a single document."""
    from app.models.document import Document

    doc = db.query(Document).filter(Document.id == document_id).first()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found.",
        )
    return DocumentResponse.model_validate(doc)


@router.post(
    "/{document_id}/summary",
    response_model=DocumentSummaryResponse,
    summary="Generate or Retrieve Document Summary",
)
async def summarize_document_endpoint(
    document_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentSummaryResponse:
    """Generate a full-document AI summary (or return the cached summary from SQLite)."""
    try:
        doc, cached = generate_document_summary(db, document_id, settings)
        return DocumentSummaryResponse(
            document_id=doc.id,
            filename=doc.filename,
            summary=doc.summary or "",
            cached=cached,
        )
    except RAGServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
