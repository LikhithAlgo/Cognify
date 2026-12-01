import json
import logging
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from fastapi import status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.document import Document
from app.models.message import Message
from app.schemas.conversation import (
    ConversationDetailResponse,
    ConversationResponse,
    MessageResponse,
)

logger = logging.getLogger("cognify.conversation_service")


class ConversationServiceError(Exception):
    """Base exception for conversation management errors."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class ConversationNotFoundError(ConversationServiceError):
    """Raised when a conversation ID does not exist."""

    def __init__(self, conversation_id: str):
        super().__init__(
            f"Conversation '{conversation_id}' not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )


def derive_title_from_query(query: str, max_len: int = 60) -> str:
    """Create a clean, readable conversation title from the initial user query."""
    cleaned = " ".join(query.strip().split())
    if len(cleaned) <= max_len:
        return cleaned or "New Conversation"
    return cleaned[: max_len - 3].rstrip() + "..."


def to_conversation_response(conv: Conversation) -> ConversationResponse:
    """Serialize a Conversation ORM instance to ConversationResponse."""
    return ConversationResponse(
        id=conv.id,
        title=conv.title,
        document_ids=[doc.id for doc in (conv.documents or [])],
        message_count=len(conv.messages or []),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def to_conversation_detail_response(conv: Conversation) -> ConversationDetailResponse:
    """Serialize a Conversation ORM instance including ordered messages."""
    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        document_ids=[doc.id for doc in (conv.documents or [])],
        message_count=len(conv.messages or []),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[MessageResponse.model_validate(m) for m in (conv.messages or [])],
    )


def create_conversation(
    db: Session,
    title: Optional[str] = None,
    document_ids: Optional[List[str]] = None,
) -> Conversation:
    """Create and persist a new conversation, optionally scoped to documents."""
    clean_title = (title or "New Conversation").strip() or "New Conversation"
    conv = Conversation(title=clean_title[:255])

    if document_ids:
        docs = db.query(Document).filter(Document.id.in_(document_ids)).all()
        conv.documents = docs

    try:
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return conv
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed creating conversation: %s", exc)
        raise ConversationServiceError(
            "Database error creating conversation.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def list_conversations(db: Session, limit: int = 50) -> List[Conversation]:
    """Return conversations ordered by most recently updated."""
    return (
        db.query(Conversation)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .all()
    )


def get_conversation(db: Session, conversation_id: str) -> Conversation:
    """Fetch a single conversation by ID or raise ConversationNotFoundError."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise ConversationNotFoundError(conversation_id)
    return conv


def update_conversation_title(
    db: Session, conversation_id: str, title: str
) -> Conversation:
    """Rename an existing conversation."""
    conv = get_conversation(db, conversation_id)
    cleaned = title.strip()
    if not cleaned:
        raise ConversationServiceError("Conversation title cannot be empty.")
    conv.title = cleaned[:255]
    conv.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(conv)
        return conv
    except SQLAlchemyError as exc:
        db.rollback()
        raise ConversationServiceError(
            "Database error updating conversation.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def delete_conversation(db: Session, conversation_id: str) -> None:
    """Delete a conversation and all of its messages."""
    conv = get_conversation(db, conversation_id)
    try:
        db.delete(conv)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise ConversationServiceError(
            "Database error deleting conversation.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def add_message_to_conversation(
    db: Session,
    conversation: Conversation,
    role: str,
    content: str,
    sources: Optional[List[dict]] = None,
    relevant_documents: Optional[List[dict]] = None,
) -> Message:
    """Append a user or assistant message to a conversation and bump updated_at."""
    msg = Message(
        conversation_id=conversation.id,
        role=role,
        content=content,
        sources=sources,
        relevant_documents=relevant_documents,
    )
    conversation.updated_at = datetime.now(timezone.utc)
    try:
        db.add(msg)
        db.commit()
        db.refresh(msg)
        return msg
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed saving message: %s", exc)
        raise ConversationServiceError(
            "Database error saving message.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc


def export_conversation(
    db: Session, conversation_id: str, export_format: str = "markdown"
) -> Tuple[str, str, str]:
    """
    Export a conversation's full history and citations as Markdown or JSON.
    Returns (content, media_type, download_filename).
    """
    conv = get_conversation(db, conversation_id)
    fmt = export_format.strip().lower()
    safe_slug = "".join(
        ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in conv.title
    ).strip("_")[:50] or "conversation"

    if fmt == "json":
        payload = to_conversation_detail_response(conv).model_dump(mode="json")
        return (
            json.dumps(payload, indent=2),
            "application/json",
            f"{safe_slug}.json",
        )

    if fmt in ("markdown", "md"):
        lines = [
            f"# {conv.title}",
            "",
            f"*Exported from Cognify · {conv.created_at.strftime('%Y-%m-%d %H:%M UTC')}*",
            "",
            "---",
            "",
        ]
        for msg in conv.messages or []:
            speaker = "User" if msg.role == "user" else "Cognify"
            lines.append(f"### {speaker}")
            lines.append("")
            lines.append(msg.content)
            lines.append("")

            if msg.role == "assistant" and msg.sources:
                lines.append("**Sources:**")
                seen = set()
                for src in msg.sources:
                    doc_name = src.get("document_name", "Document")
                    page = src.get("page_number", "?")
                    key = (doc_name, page)
                    if key not in seen:
                        seen.add(key)
                        lines.append(f"- {doc_name} (Page {page})")
                lines.append("")

            lines.append("---")
            lines.append("")

        return (
            "\n".join(lines),
            "text/markdown; charset=utf-8",
            f"{safe_slug}.md",
        )

    raise ConversationServiceError(
        "Unsupported export format. Use 'markdown' or 'json'."
    )
