"""Settings status and server-side Claude API key configuration routes."""

from pathlib import Path
import anthropic
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user, require_owner, verify_csrf
from app.auth.models import User
from app.config import BASE_DIR, settings


router = APIRouter(prefix="/api/settings", tags=["settings"])


class SettingsStatusResponse(BaseModel):
    claude_configured: bool
    provider: str
    model: str


class ClaudeKeyRequest(BaseModel):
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


@router.get("/status", response_model=SettingsStatusResponse)
def get_settings_status(
    _: User = Depends(get_current_user),
) -> SettingsStatusResponse:
    """Return whether Claude LLM is configured server-side (never exposes the key)."""
    return SettingsStatusResponse(
        claude_configured=bool(settings.ANTHROPIC_API_KEY.strip()),
        provider=settings.CHAT_LLM_PROVIDER,
        model=settings.CHAT_MODEL,
    )


@router.post("/claude-key", response_model=SettingsStatusResponse)
def save_claude_key(
    payload: ClaudeKeyRequest,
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
        # Network timeout or transient issue shouldn't crash; still warn clearly
        raise HTTPException(
            status_code=502,
            detail="Could not verify key with Anthropic right now. Check internet access and try again.",
        )

    env_path = BASE_DIR / ".env"
    _upsert_env_var(env_path, "ANTHROPIC_API_KEY", cleaned_key)
    settings.ANTHROPIC_API_KEY = cleaned_key

    return SettingsStatusResponse(
        claude_configured=True,
        provider=settings.CHAT_LLM_PROVIDER,
        model=settings.CHAT_MODEL,
    )
