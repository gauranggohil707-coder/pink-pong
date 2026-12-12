"""Pydantic schemas for the AI CFO chatbot API."""

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


BlockType = Literal[
    "kpi_cards",
    "line_chart",
    "bar_chart",
    "pie_chart",
    "comparison_chart",
    "table",
    "warning",
    "reminder_drafts",
]


class ChatRequest(BaseModel):
    session_id: str = Field(default="default", min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("session_id")
    @classmethod
    def check_session_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("session_id cannot be empty")
        return cleaned

    @field_validator("message")
    @classmethod
    def check_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Please enter a question.")
        return cleaned


class UIBlock(BaseModel):
    type: BlockType
    data: dict[str, Any]


class ChatAction(BaseModel):
    id: str
    label: str


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    blocks: list[UIBlock] = Field(default_factory=list)
    actions: list[ChatAction] = Field(default_factory=list)
    data_sources: list[str] = Field(default_factory=list)
    as_of_date: str | None = None
    status: Literal["ok", "partial", "error"] = "ok"


class ChatSuggestionsResponse(BaseModel):
    suggestions: list[str]


class ChatHistoryItem(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    blocks: list[UIBlock] = Field(default_factory=list)
    actions: list[ChatAction] = Field(default_factory=list)
    data_sources: list[str] = Field(default_factory=list)
    as_of_date: str | None = None
    status: Literal["ok", "partial", "error"] = "ok"
    created_at: str


class ChatHistoryResponse(BaseModel):
    session_id: str
    messages: list[ChatHistoryItem]
