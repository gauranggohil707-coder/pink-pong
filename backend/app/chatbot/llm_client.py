"""Thin LLM client wrappers supporting Google Gemini and Anthropic tool-calling."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any, Protocol
import uuid
import anthropic
import httpx

from app.config import settings


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    thought_signature: str | None = None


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


def _to_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert JSON Schema dict to the OpenAPI 3.0 Schema subset expected by Gemini REST."""
    schema_type = str(schema.get("type", "object")).upper()
    out: dict[str, Any] = {"type": schema_type}

    if "description" in schema and schema["description"]:
        out["description"] = str(schema["description"])
    if "enum" in schema:
        out["enum"] = list(schema["enum"])

    if schema_type == "OBJECT":
        raw_props = schema.get("properties") or {}
        out["properties"] = {
            key: _to_gemini_schema(prop_schema)
            for key, prop_schema in raw_props.items()
        }
        req = schema.get("required") or []
        if req:
            out["required"] = list(req)
    elif schema_type == "ARRAY" and "items" in schema:
        out["items"] = _to_gemini_schema(schema["items"])

    return out


class GeminiLLMClient:
    """Thin REST client around Google Gemini generateContent with function calling."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        timeout_seconds: int | None = None,
    ) -> None:
        self.api_key = (api_key if api_key is not None else settings.GEMINI_API_KEY).strip()
        raw_model = (model or settings.CHAT_MODEL).strip()
        self.model = raw_model if raw_model.startswith("gemini-") else "gemini-3.5-flash-lite"
        self.max_tokens = max_tokens or settings.CHAT_MAX_TOKENS
        self.timeout_seconds = timeout_seconds or settings.CHAT_TIMEOUT_SECONDS

    def _convert_tools(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        declarations: list[dict[str, Any]] = []
        for tool in tools:
            declarations.append(
                {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": _to_gemini_schema(
                        tool.get("input_schema") or {"type": "object", "properties": {}}
                    ),
                }
            )
        return [{"functionDeclarations": declarations}] if declarations else []

    def _convert_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        contents: list[dict[str, Any]] = []
        id_to_name: dict[str, str] = {}

        for msg in messages:
            role = "model" if msg.get("role") == "assistant" else "user"
            content = msg.get("content")
            if isinstance(content, str):
                if content.strip():
                    contents.append({"role": role, "parts": [{"text": content}]})
                continue

            if not isinstance(content, list):
                continue

            parts: list[dict[str, Any]] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text" and block.get("text"):
                    parts.append({"text": str(block["text"])})
                elif btype == "tool_use":
                    tc_id = str(block.get("id", ""))
                    tc_name = str(block.get("name", ""))
                    if tc_id and tc_name:
                        id_to_name[tc_id] = tc_name
                    part: dict[str, Any] = {
                        "functionCall": {
                            "name": tc_name,
                            "args": dict(block.get("input") or {}),
                        }
                    }
                    if block.get("thought_signature"):
                        part["thoughtSignature"] = str(block["thought_signature"])
                    parts.append(part)
                elif btype == "tool_result":
                    tc_id = str(block.get("tool_use_id", ""))
                    tc_name = str(block.get("name") or id_to_name.get(tc_id) or "unknown_tool")
                    raw_payload = block.get("content", "{}")
                    if isinstance(raw_payload, str):
                        try:
                            parsed = json.loads(raw_payload)
                        except json.JSONDecodeError:
                            parsed = {"result": raw_payload}
                    else:
                        parsed = raw_payload
                    response_obj = parsed if isinstance(parsed, dict) else {"result": parsed}
                    parts.append(
                        {
                            "functionResponse": {
                                "name": tc_name,
                                "response": response_obj,
                            }
                        }
                    )

            if parts:
                contents.append({"role": role, "parts": parts})

        return contents

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMTurnResponse:
        if not self.api_key:
            raise LLMUnavailableError("Gemini API key is not configured.")

        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": self._convert_messages(messages),
            "generationConfig": {
                "maxOutputTokens": self.max_tokens,
                "temperature": 0.2,
            },
        }
        gemini_tools = self._convert_tools(tools)
        if gemini_tools:
            payload["tools"] = gemini_tools

        url = f"{self.BASE_URL}/{self.model}:generateContent"
        try:
            resp = httpx.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": self.api_key,
                },
                json=payload,
                timeout=float(self.timeout_seconds),
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            raise LLMUnavailableError(f"Gemini LLM request failed: {type(exc).__name__}") from exc

        candidates = data.get("candidates") or []
        if not candidates:
            raise LLMUnavailableError("Gemini returned no candidates.")

        first = candidates[0]
        parts = (first.get("content") or {}).get("parts") or []
        text_parts: list[str] = []
        tool_calls: list[LLMToolCall] = []

        for part in parts:
            if not isinstance(part, dict):
                continue
            if "text" in part and part["text"]:
                text_parts.append(str(part["text"]))
            if "functionCall" in part and isinstance(part["functionCall"], dict):
                fc = part["functionCall"]
                tool_calls.append(
                    LLMToolCall(
                        id=f"gem_{uuid.uuid4().hex[:12]}",
                        name=str(fc.get("name", "")),
                        arguments=dict(fc.get("args") or {}),
                        thought_signature=part.get("thoughtSignature"),
                    )
                )

        return LLMTurnResponse(
            text="\n".join(p for p in text_parts if p).strip(),
            tool_calls=tool_calls,
            stop_reason="tool_use" if tool_calls else str(first.get("finishReason", "STOP")),
        )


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
        raw_model = (model or settings.CHAT_MODEL).strip()
        self.model = raw_model if raw_model.startswith("claude-") else "claude-sonnet-5-5"
        self.max_tokens = max_tokens or settings.CHAT_MAX_TOKENS
        self.timeout_seconds = timeout_seconds or settings.CHAT_TIMEOUT_SECONDS

    def generate(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMTurnResponse:
        if not self.api_key:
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


def create_default_llm_client() -> LLMClientProtocol:
    """Instantiate the configured LLM provider (defaults to Gemini; falls back smoothly)."""
    provider = settings.CHAT_LLM_PROVIDER.strip().lower()
    if provider == "anthropic":
        return AnthropicLLMClient()
    return GeminiLLMClient()
