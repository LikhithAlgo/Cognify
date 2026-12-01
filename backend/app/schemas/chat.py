from typing import List, Optional

from pydantic import BaseModel, Field


class ChatMessageRequest(BaseModel):
    """Conversational question-answering request payload."""

    conversation_id: Optional[str] = Field(
        default=None,
        description="Existing conversation ID. If omitted, a new conversation is created.",
    )
    query: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="User question to answer from uploaded documents.",
    )
    document_ids: Optional[List[str]] = Field(
        default=None,
        description="Optional list of document IDs to restrict retrieval scope.",
    )


class SourceCitation(BaseModel):
    """Traceable source metadata built from retrieved ChromaDB chunks."""

    document_id: str
    document_name: str
    page_number: int
    chunk_id: str
    similarity_score: Optional[float] = None
    excerpt: str


class RelevantDocumentInfo(BaseModel):
    """Summary of each document referenced in the retrieved context."""

    document_id: str
    document_name: str
    matched_pages: List[int]


class ChatMessageResponse(BaseModel):
    """Grounded RAG answer with verified source citations and conversation metadata."""

    conversation_id: str
    conversation_title: str
    message_id: Optional[str] = None
    answer: str
    sources: List[SourceCitation]
    relevant_documents: List[RelevantDocumentInfo]
