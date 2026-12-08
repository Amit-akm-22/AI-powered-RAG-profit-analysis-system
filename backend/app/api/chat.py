"""AI Profit Analysis chat and conversation history endpoints."""

from fastapi import APIRouter, Depends, Query

from app.container import AppContainer, get_container
from app.models.schemas import (
    ChatHistoryResponse,
    ChatRequest,
    ChatResponse,
    ClearChatResponse,
)

router = APIRouter(prefix="/api/chat", tags=["AI Chat"])


@router.post("", response_model=ChatResponse)
def chat_query(
    payload: ChatRequest,
    container: AppContainer = Depends(get_container),
) -> ChatResponse:
    """Process a natural-language question through the LangGraph RAG workflow."""
    return container.workflow.run(
        query=payload.query,
        session_id=payload.session_id,
        include_retrieval_trace=payload.include_retrieval_trace,
    )


@router.get("/history", response_model=ChatHistoryResponse)
def get_chat_history(
    session_id: str = Query(default="default", min_length=1, max_length=128),
    container: AppContainer = Depends(get_container),
) -> ChatHistoryResponse:
    """Retrieve stored conversation history for a session."""
    return container.conversation_service.get_history(session_id=session_id)


@router.delete("/history", response_model=ClearChatResponse)
def clear_chat_history(
    session_id: str = Query(default="default", min_length=1, max_length=128),
    container: AppContainer = Depends(get_container),
) -> ClearChatResponse:
    """Clear conversation history and follow-up context for a session."""
    existed = container.conversation_service.clear_history(session_id=session_id)
    return ClearChatResponse(
        session_id=session_id,
        cleared=existed,
        message="Conversation history cleared." if existed else "No active history found for this session.",
    )
