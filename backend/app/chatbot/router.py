"""FastAPI router for Cash-Flow Agent AI CFO chatbot endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, verify_csrf
from app.auth.models import User
from app.auth.security import rate_limiter
from app.chatbot.orchestrator import (
    clear_session_history,
    get_session_history,
    run_chat_turn,
)
from app.chatbot.schemas import (
    ChatHistoryResponse,
    ChatRequest,
    ChatResponse,
    ChatSuggestionsResponse,
)
from app.database.db import get_db


router = APIRouter(prefix="/api/chat", tags=["chatbot"])

SUGGESTED_QUESTIONS = [
    "What is my current cash position?",
    "Predict my cash flow for the next 30 days.",
    "Which customers have the highest payment risk?",
    "Which invoices are overdue?",
    "When does cash run out (Day Zero)?",
    "What if my sales decrease by 20%?",
    "Draft payment reminders for high-risk customers.",
]


@router.post("", response_model=ChatResponse)
def post_chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ChatResponse:
    if not rate_limiter.allow(f"chat:{current_user.id}", max_requests=30, window_seconds=60):
        raise HTTPException(
            status_code=429,
            detail="You are sending messages too quickly. Please wait a moment.",
        )

    return run_chat_turn(
        db=db,
        owner_id=current_user.id,
        session_id=payload.session_id,
        message=payload.message,
    )


@router.get("/suggestions", response_model=ChatSuggestionsResponse)
def get_chat_suggestions(
    _: User = Depends(get_current_user),
) -> ChatSuggestionsResponse:
    return ChatSuggestionsResponse(suggestions=SUGGESTED_QUESTIONS)


@router.get("/session/{session_id}", response_model=ChatHistoryResponse)
def get_chat_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatHistoryResponse:
    messages = get_session_history(db, owner_id=current_user.id, session_id=session_id)
    return ChatHistoryResponse(session_id=session_id, messages=messages)


@router.delete("/session/{session_id}")
def delete_chat_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    clear_session_history(db, owner_id=current_user.id, session_id=session_id)
    return {"status": "ok"}
