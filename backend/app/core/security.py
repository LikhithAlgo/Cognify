import hashlib
import re
from pathlib import Path
from typing import Optional

from fastapi import status

ALLOWED_PDF_MIME_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/acrobat",
    "applications/vnd.pdf",
    "text/pdf",
    "text/x-pdf",
}


class FileValidationError(Exception):
    """Raised when an uploaded file fails security, type, or size validation."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def sanitize_filename(filename: Optional[str]) -> str:
    """
    Strip directory traversal segments and unsafe characters from a filename.
    Ensures the resulting name ends with '.pdf'.
    """
    if not filename or not filename.strip():
        return "document.pdf"

    # Take only the final path component to prevent path traversal (../ or ..\)
    base_name = Path(filename.replace("\\", "/")).name
    # Keep alphanumeric characters, dots, underscores, hyphens, and spaces
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base_name).strip()
    cleaned = cleaned.lstrip(".")

    if not cleaned:
        cleaned = "document.pdf"

    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"

    return cleaned[:255]


def validate_pdf_extension_and_mime(
    filename: Optional[str], content_type: Optional[str]
) -> None:
    """Validate that the uploaded file has a .pdf extension and a PDF MIME type."""
    if not filename or not filename.strip():
        raise FileValidationError("Uploaded file must have a valid filename.")

    if Path(filename).suffix.lower() != ".pdf":
        raise FileValidationError(
            f"Invalid file type for '{filename}'. Only PDF (.pdf) files are allowed."
        )

    if content_type and content_type.lower() not in ALLOWED_PDF_MIME_TYPES:
        raise FileValidationError(
            f"Invalid MIME type '{content_type}' for '{filename}'. Expected application/pdf."
        )


def validate_file_size(size_bytes: int, max_size_bytes: int, filename: str) -> None:
    """Ensure the file is non-empty and within the configured maximum size."""
    if size_bytes == 0:
        raise FileValidationError(
            f"File '{filename}' is empty (0 bytes).",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if size_bytes > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise FileValidationError(
            f"File '{filename}' exceeds the maximum allowed size of {max_mb} MB.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )


def validate_pdf_magic_bytes(content: bytes, filename: str) -> None:
    """Verify the file header starts with the %PDF- magic signature."""
    if not content.lstrip()[:5] == b"%PDF-":
        raise FileValidationError(
            f"File '{filename}' is not a valid PDF document (invalid PDF header)."
        )


def compute_sha256(content: bytes) -> str:
    """Compute the SHA-256 hex digest of raw file bytes."""
    return hashlib.sha256(content).hexdigest()
