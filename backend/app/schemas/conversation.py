from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    """Payload to create a new conversation session."""

    title: Optional[str] = Field(default="New Conversation", max_length=255)
    document_ids: Optional[List[str]] = Field(default=None)


class ConversationUpdate(BaseModel):
    """Payload to rename an existing conversation."""

    title: str = Field(..., min_length=1, max_length=255)


class MessageResponse(BaseModel):
    """Serialized chat message with stored citations."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    sources: Optional[List[Any]] = None
    relevant_documents: Optional[List[Any]] = None
    created_at: datetime


class ConversationResponse(BaseModel):
    """Summary representation of a conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    document_ids: List[str] = Field(default_factory=list)
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(ConversationResponse):
    """Conversation with full ordered message history."""

    messages: List[MessageResponse] = Field(default_factory=list)


class ConversationDeleteResponse(BaseModel):
    """Response returned after deleting a conversation."""

    deleted: bool
    id: str
    message: str
