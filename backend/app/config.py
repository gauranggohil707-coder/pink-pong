"""Application configuration loaded from environment variables."""

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "sme_cashflow.db"


class Settings(BaseSettings):
    """Runtime settings for the SME Cash Flow Agent backend."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = Field(
        default=f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"
    )
    USE_REAL_MODEL: bool = Field(default=True)

    # Auth & Security
    JWT_SECRET: str = Field(
        default="dev-cash-flow-agent-local-jwt-secret-change-in-production-32b"
    )
    ACCESS_TOKEN_MINUTES: int = Field(default=15)
    REFRESH_TOKEN_DAYS: int = Field(default=7)
    RESET_TOKEN_MINUTES: int = Field(default=30)
    COOKIE_SECURE: bool = Field(default=False)
    FRONTEND_ORIGIN: str = Field(default="http://localhost:5173")
    LOGIN_MAX_FAILURES: int = Field(default=5)
    LOGIN_LOCKOUT_MINUTES: int = Field(default=15)
    CORS_ORIGINS: list[str] = Field(
        default=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
        ]
    )

    # AI CFO Chatbot (Phase B)
    GEMINI_API_KEY: str = Field(default="")
    ANTHROPIC_API_KEY: str = Field(default="")
    CHAT_LLM_PROVIDER: str = Field(default="gemini")
    CHAT_MODEL: str = Field(default="gemini-3.5-flash-lite")
    CHAT_MAX_TOKENS: int = Field(default=1024)
    CHAT_TIMEOUT_SECONDS: int = Field(default=25)

    def allowed_cors_origins(self) -> list[str]:
        origins = list(self.CORS_ORIGINS)
        if self.FRONTEND_ORIGIN and self.FRONTEND_ORIGIN not in origins:
            origins.append(self.FRONTEND_ORIGIN)
        return [o for o in origins if o != "*"]


settings = Settings()
