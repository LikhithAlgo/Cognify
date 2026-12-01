from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.schemas.chat import ChatMessageRequest, ChatMessageResponse
from app.services.rag_service import RAGServiceError, answer_question

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post(
    "/message",
    response_model=ChatMessageResponse,
    summary="Ask a Grounded Question (Conversational RAG)",
)
async def chat_message(
    payload: ChatMessageRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatMessageResponse:
    """
    Answer a user question using semantic retrieval from ChromaDB and Groq LLM,
    persisting conversation turns and verified source citations in SQLite.
    """
    try:
        return answer_question(
            db=db,
            query=payload.query,
            settings=settings,
            document_ids=payload.document_ids,
            conversation_id=payload.conversation_id,
        )
    except RAGServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
