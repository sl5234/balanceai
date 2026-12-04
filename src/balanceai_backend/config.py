import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from balanceai_backend.paths import SECRETS_DIR


class Settings(BaseSettings):
    """Application settings, read from balanceai_backend_secrets/.env (or the
    environment). Copy .env.example there and fill in your own keys."""

    # Plaid
    plaid_client_id: str | None = None
    plaid_secret: str | None = None
    plaid_env: str = "sandbox"

    # AI providers
    anthropic_api_key: str | None = None  # classification, receipt OCR, analyze
    gemini_api_key: str | None = None  # create_report_definition
    tavily_api_key: str | None = None  # merchant lookup during classification

    # Logs keep ids, counts and error types only. Set BALANCEAI_LOG_CONTENT=1 to
    # also log questions, SQL, rows and AI replies while debugging (SBL-4).
    log_content: bool = Field(default=False, validation_alias="BALANCEAI_LOG_CONTENT")

    model_config = SettingsConfigDict(
        # BALANCEAI_ENV_FILE points elsewhere, e.g. a nonexistent file for tests.
        env_file=os.environ.get("BALANCEAI_ENV_FILE") or SECRETS_DIR / ".env",
        case_sensitive=False,
        extra="ignore",  # Ignore extra fields from environment variables
    )

    def require(self, name: str) -> str:
        """A setting that must be set, e.g. require("anthropic_api_key").

        Raises:
            RuntimeError: naming the missing variable and where to set it.
        """
        value = getattr(self, name)
        if not value:
            raise RuntimeError(
                f"{name.upper()} isn't set. Add it to balanceai_backend_secrets/.env "
                "(see .env.example)."
            )
        return value


settings = Settings()
