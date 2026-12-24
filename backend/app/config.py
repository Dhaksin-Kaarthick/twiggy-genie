from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def resolve_repo_path(value: str | Path) -> Path:
    """Resolve a path relative to the repository root when not absolute.

    Preserves explicitly supplied absolute paths (and expands `~`).
    """
    p = Path(value).expanduser()
    return p.resolve() if p.is_absolute() else (PROJECT_ROOT / p).resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://twiggy:twiggy_dev_password@localhost:5432/twiggy_genie"
    SYNC_DATABASE_URL: str = "postgresql+psycopg://twiggy:twiggy_dev_password@localhost:5432/twiggy_genie"

    # Dataset & reports (relative paths resolve against PROJECT_ROOT)
    DATASET_PATH: str = "dataset"
    REPORTS_DIR: str = "reports"

    # Security
    JWT_SECRET_KEY: str = "dev-twiggy-genie-secret-change-in-production-9f8e7d6c5b4a"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    CONFIRMATION_TTL_SECONDS: int = 600
    HIGH_VALUE_THRESHOLD_INR: int = 2000

    # Services
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    MCP_HOST: str = "0.0.0.0"
    MCP_PORT: int = 8001
    MCP_SERVER_URL: str = "http://127.0.0.1:8001/mcp"
    # Bare hostnames (no scheme) allowed in the HTTP Host header by MCP DNS-rebinding protection.
    MCP_ALLOWED_HOSTS: str = "127.0.0.1:*,localhost:*,[::1]:*,twiggy-genie-5nsi.onrender.com"
    # Full origins (with scheme) allowed in the HTTP Origin header by MCP DNS-rebinding protection.
    MCP_ALLOWED_ORIGINS: str = (
        "http://127.0.0.1:*,http://localhost:*,http://[::1]:*,"
        "https://twiggy-genie-5nsi.onrender.com,https://twiggy-genie-gamma-ten.vercel.app"
    )
    API_BASE_URL: str = "http://127.0.0.1:8000"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Simulator
    ENABLE_EMBEDDED_SIMULATOR: bool = True
    SIMULATOR_INTERVAL_SECONDS: int = 8

    # LLM
    LLM_PROVIDER: str = "auto"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_MAX_TOOL_ITERATIONS: int = 8
    GEMINI_TIMEOUT_SECONDS: int = 30
    GEMINI_MAX_HISTORY_MESSAGES: int = 16
    GEMINI_ALLOW_FALLBACK_ON_ERROR: bool = False
    # Server-side speech-to-text fallback (for browsers without Web Speech API, e.g. Firefox)
    # Reuses GEMINI_API_KEY on the server only; never exposes credentials to the browser.
    VOICE_TRANSCRIPTION_ENABLED: bool = True
    VOICE_TRANSCRIPTION_MODEL: str = ""
    VOICE_MAX_AUDIO_BYTES: int = 5 * 1024 * 1024
    VOICE_TRANSCRIPTION_TIMEOUT_SECONDS: int = 30
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-3-5-sonnet-20241022"

    # Commerce pricing defaults
    DELIVERY_FEE_BASE_INR: int = 29
    TAX_RATE: float = 0.05

    @property
    def dataset_dir(self) -> Path:
        return resolve_repo_path(self.DATASET_PATH)

    @property
    def reports_dir(self) -> Path:
        return resolve_repo_path(self.REPORTS_DIR)

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def mcp_allowed_hosts_list(self) -> List[str]:
        return list(dict.fromkeys(h.strip() for h in self.MCP_ALLOWED_HOSTS.split(",") if h.strip()))

    @property
    def mcp_allowed_origins_list(self) -> List[str]:
        return list(dict.fromkeys(o.strip() for o in self.MCP_ALLOWED_ORIGINS.split(",") if o.strip()))

    @property
    def active_llm_provider(self) -> str:
        prov = (self.LLM_PROVIDER or "auto").strip().lower()
        if prov == "auto":
            if self.GEMINI_API_KEY.strip():
                return "gemini"
            return "local"
        return prov

    @property
    def active_voice_model(self) -> str:
        return (self.VOICE_TRANSCRIPTION_MODEL or "").strip() or self.GEMINI_MODEL

    def validate_llm_config(self) -> list[str]:
        """Validate LLM configuration at startup and return human-readable issues."""
        issues: list[str] = []
        prov = (self.LLM_PROVIDER or "auto").strip().lower()
        if prov not in {"auto", "gemini", "local", "openai", "anthropic"}:
            issues.append(f"Unsupported LLM_PROVIDER='{self.LLM_PROVIDER}'. Expected one of: auto, gemini, local.")
        if prov == "gemini":
            if not self.GEMINI_API_KEY.strip():
                issues.append("LLM_PROVIDER=gemini requires a non-empty GEMINI_API_KEY.")
            if not self.GEMINI_MODEL.strip():
                issues.append("LLM_PROVIDER=gemini requires a non-empty GEMINI_MODEL.")
        if prov in {"openai", "anthropic"}:
            issues.append(
                f"LLM_PROVIDER={prov} is reserved in configuration but not yet implemented in the agent runtime; use 'gemini' or 'local'."
            )
        return issues


@lru_cache
def get_settings() -> Settings:
    return Settings()
