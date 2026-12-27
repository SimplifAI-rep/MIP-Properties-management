from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DB_PATH = PROJECT_ROOT / "simplifai.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = (
        "sqlite:///" + str(DEFAULT_DB_PATH).replace("\\", "/")
    )
    import_amount_tolerance: float = 0.0
    default_currency: str = "ILS"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_origin_regex: str = r"https://.*\.vercel\.app"

    storage_dir: str = str(PROJECT_ROOT / "storage")
    upload_max_bytes: int = 10 * 1024 * 1024

    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str = "https://api.openai.com/v1"

    # Feedback form → your inbox (SMTP)
    feedback_to_email: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True

    # Admin login (optional). When set, database reset requires this password.
    admin_password: str = ""
    admin_token_hours: float = 12.0
    # Optional separate HMAC secret for admin tokens. Empty keeps today's signing
    # (derived from ADMIN_PASSWORD) so current logins stay valid until you set this.
    admin_token_secret: str = ""

    # Public site URL used in invite, confirm, and password-reset emails.
    app_public_url: str = "http://localhost:5173"
    user_session_hours: float = 12.0
    # Local only: log invite/reset links when SMTP is missing or for debugging.
    auth_dev_log_links: bool = False

    # FastAPI /docs. Default on so current local and live behavior stays the same.
    # Set ENABLE_API_DOCS=false later in production when you choose to hide the map.
    enable_api_docs: bool = True

    # Unexpected error text in API responses. Default on so current messages stay.
    # Set DEBUG_ERRORS=false later in production to hide internals.
    debug_errors: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
