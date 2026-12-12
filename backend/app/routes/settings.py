"""Settings status and server-side Gemini / Claude API key configuration routes."""

from pathlib import Path
import anthropic
from fastapi import APIRouter, Depends, HTTPException
import httpx
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user, require_owner, verify_csrf
from app.auth.models import User
from app.config import BASE_DIR, settings


router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsStatusResponse(BaseModel):
    gemini_configured: bool
    claude_configured: bool
    llm_configured: bool
    provider: str
    model: str


class ApiKeyRequest(BaseModel):
    api_key: str = Field(min_length=10, max_length=300)


def _upsert_env_var(env_path: Path, key: str, value: str) -> None:
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    updated = False
    new_lines: list[str] = []
    for line in lines:
        if line.startswith(f"{key}="):
            new_lines.append(f"{key}={value}")
            updated = True
        else:
            new_lines.append(line)

    if not updated:
        new_lines.append(f"{key}={value}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def _status_payload() -> SettingsStatusResponse:
    gemini_ok = bool(settings.GEMINI_API_KEY.strip())
    claude_ok = bool(settings.ANTHROPIC_API_KEY.strip())
    provider = settings.CHAT_LLM_PROVIDER.strip().lower() or "gemini"
    llm_ok = gemini_ok if provider == "gemini" else claude_ok
    return SettingsStatusResponse(
        gemini_configured=gemini_ok,
        claude_configured=claude_ok,
        llm_configured=llm_ok,
        provider=settings.CHAT_LLM_PROVIDER,
        model=settings.CHAT_MODEL,
    )


@router.get("/status", response_model=SettingsStatusResponse)
def get_settings_status(
    _: User = Depends(get_current_user),
) -> SettingsStatusResponse:
    """Return whether Gemini/Claude LLM is configured server-side (never exposes keys)."""
    return _status_payload()


@router.post("/gemini-key", response_model=SettingsStatusResponse)
def save_gemini_key(
    payload: ApiKeyRequest,
    _: User = Depends(require_owner),
    __: None = Depends(verify_csrf),
) -> SettingsStatusResponse:
    """Validate a Google Gemini API key and persist it server-side in backend/.env."""
    cleaned_key = payload.api_key.strip()
    if not cleaned_key.startswith("AIza") or len(cleaned_key) < 25:
        raise HTTPException(
            status_code=422,
            detail="Please enter a valid Google Gemini API key starting with AIza.",
        )

    try:
        resp = httpx.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"pageSize": 1},
            headers={"x-goog-api-key": cleaned_key},
            timeout=10.0,
        )
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not verify key with Google Gemini right now. Check internet access and try again.",
        )

    if resp.status_code in (400, 401, 403):
        raise HTTPException(
            status_code=422,
            detail="Google Gemini rejected that API key. Please verify the key in Google AI Studio and try again.",
        )
    if resp.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail="Could not verify key with Google Gemini right now. Check internet access and try again.",
        )

    active_model = settings.CHAT_MODEL.strip()
    if not active_model.startswith("gemini-"):
        active_model = "gemini-2.5-flash"

    env_path = BASE_DIR / ".env"
    _upsert_env_var(env_path, "GEMINI_API_KEY", cleaned_key)
    _upsert_env_var(env_path, "CHAT_LLM_PROVIDER", "gemini")
    _upsert_env_var(env_path, "CHAT_MODEL", active_model)
    settings.GEMINI_API_KEY = cleaned_key
    settings.CHAT_LLM_PROVIDER = "gemini"
    settings.CHAT_MODEL = active_model

    return _status_payload()


@router.post("/claude-key", response_model=SettingsStatusResponse)
def save_claude_key(
    payload: ApiKeyRequest,
    _: User = Depends(require_owner),
    __: None = Depends(verify_csrf),
) -> SettingsStatusResponse:
    """Validate an Anthropic API key and persist it server-side in backend/.env."""
    cleaned_key = payload.api_key.strip()
    if not cleaned_key.startswith("sk-ant-"):
        raise HTTPException(
            status_code=422,
            detail="Please enter a valid Anthropic API key starting with sk-ant-.",
        )

    try:
        client = anthropic.Anthropic(api_key=cleaned_key, timeout=10.0)
        client.models.list(limit=1)
    except anthropic.AuthenticationError as exc:
        raise HTTPException(
            status_code=422,
            detail="Anthropic rejected that API key. Please check your key and try again.",
        ) from exc
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not verify key with Anthropic right now. Check internet access and try again.",
        )

    env_path = BASE_DIR / ".env"
    _upsert_env_var(env_path, "ANTHROPIC_API_KEY", cleaned_key)
    _upsert_env_var(env_path, "CHAT_LLM_PROVIDER", "anthropic")
    settings.ANTHROPIC_API_KEY = cleaned_key
    settings.CHAT_LLM_PROVIDER = "anthropic"

    return _status_payload()
