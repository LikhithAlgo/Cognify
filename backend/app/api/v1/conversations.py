from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.conversation import (
    ConversationCreate,
    ConversationDeleteResponse,
    ConversationDetailResponse,
    ConversationResponse,
    ConversationUpdate,
)
from app.services.conversation_service import (
    ConversationNotFoundError,
    ConversationServiceError,
    create_conversation,
    delete_conversation,
    export_conversation,
    get_conversation,
    list_conversations,
    to_conversation_detail_response,
    to_conversation_response,
    update_conversation_title,
)

router = APIRouter(prefix="/conversations", tags=["Conversations"])


@router.get(
    "",
    response_model=List[ConversationResponse],
    summary="List Persistent Conversations",
)
async def get_conversations(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[ConversationResponse]:
    """Return recent conversations ordered by last activity."""
    convs = list_conversations(db, limit=limit)
    return [to_conversation_response(c) for c in convs]


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a New Conversation",
)
async def create_new_conversation(
    payload: ConversationCreate,
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Create a new persistent conversation session."""
    try:
        conv = create_conversation(
            db, title=payload.title, document_ids=payload.document_ids
        )
        return to_conversation_response(conv)
    except ConversationServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/{conversation_id}",
    response_model=ConversationDetailResponse,
    summary="Get Conversation History",
)
async def get_conversation_detail(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    """Retrieve a conversation along with all ordered messages and citations."""
    try:
        conv = get_conversation(db, conversation_id)
        return to_conversation_detail_response(conv)
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse,
    summary="Rename a Conversation",
)
async def rename_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Update a conversation's title."""
    try:
        conv = update_conversation_title(db, conversation_id, payload.title)
        return to_conversation_response(conv)
    except ConversationServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.delete(
    "/{conversation_id}",
    response_model=ConversationDeleteResponse,
    summary="Delete a Conversation",
)
async def remove_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> ConversationDeleteResponse:
    """Delete a conversation and all of its persisted messages."""
    try:
        delete_conversation(db, conversation_id)
        return ConversationDeleteResponse(
            deleted=True,
            id=conversation_id,
            message="Conversation deleted successfully.",
        )
    except ConversationServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get(
    "/{conversation_id}/export",
    summary="Export Conversation History",
)
async def export_conversation_history(
    conversation_id: str,
    format: str = Query("markdown", description="Export format: 'markdown' or 'json'"),
    db: Session = Depends(get_db),
) -> Response:
    """Export a conversation and its citations as a Markdown or JSON file."""
    try:
        content, media_type, filename = export_conversation(
            db, conversation_id, export_format=format
        )
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ConversationServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
