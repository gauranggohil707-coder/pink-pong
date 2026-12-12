"""Thin LLM client wrapper supporting Anthropic tool-calling and clean test mocking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol
import anthropic

from app.config import settings


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMTurnResponse:
    text: str
    tool_calls: list[LLMToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"


class LLMClientProtocol(Protocol):
    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMTurnResponse: ...


class LLMUnavailableError(Exception):
    """Raised when the LLM provider is unconfigured, times out, or returns an API error."""


class AnthropicLLMClient:
    """Thin wrapper around the Anthropic Python SDK."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.ANTHROPIC_API_KEY).strip()
        self.model = model or settings.CHAT_MODEL
        self.max_tokens = max_tokens or settings.CHAT_MAX_TOKENS
        self.timeout_seconds = timeout_seconds or settings.CHAT_TIMEOUT_SECONDS

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMTurnResponse:
        if not self.api_key or settings.CHAT_LLM_PROVIDER.lower() != "anthropic":
            raise LLMUnavailableError("Anthropic API key is not configured.")

        try:
            client = anthropic.Anthropic(
                api_key=self.api_key,
                timeout=float(self.timeout_seconds),
            )
            resp = client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system_prompt,
                messages=messages,
                tools=tools,
            )
        except Exception as exc:
            raise LLMUnavailableError(f"LLM request failed: {type(exc).__name__}") from exc

        text_parts: list[str] = []
        tool_calls: list[LLMToolCall] = []
        for block in getattr(resp, "content", []) or []:
            block_type = getattr(block, "type", None)
            if block_type == "text":
                text_parts.append(getattr(block, "text", ""))
            elif block_type == "tool_use":
                tool_calls.append(
                    LLMToolCall(
                        id=str(getattr(block, "id", "")),
                        name=str(getattr(block, "name", "")),
                        arguments=dict(getattr(block, "input", {}) or {}),
                    )
                )

        return LLMTurnResponse(
            text="\n".join(p for p in text_parts if p).strip(),
            tool_calls=tool_calls,
            stop_reason=str(getattr(resp, "stop_reason", "end_turn")),
        )
