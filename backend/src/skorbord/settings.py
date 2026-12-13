"""Runtime settings, read from environment variables (no prefix)."""

import logging
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

DEFAULT_ADMIN_KEY = "dev-admin-key"
# backend/src/skorbord/settings.py -> backend/
_BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    data_dir: Path = Path("data")
    static_dir: Path = _BACKEND_DIR.parent / "web" / "dist"
    admin_key: SecretStr = SecretStr(DEFAULT_ADMIN_KEY)
    # Text answers are judged by an LLM via OpenRouter. Without a key every non-exact answer
    # goes to the host. Never log or return the key.
    openrouter_api_key: SecretStr | None = None
    judge_model: str = "deepseek/deepseek-v4.1-flash-1017"
    judge_timeout_seconds: float = 15
    photo_judge_timeout_seconds: float = 45
    # Rate limits (limits.py). Off only for tests and browser tests, which create many games
    # from one address.
    rate_limits: bool = True
    # Header the proxy puts the client's IP in (Railway's edge sets X-Real-IP); empty to use
    # the connecting address.
    client_ip_header: str = "x-real-ip"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "skorbord.db"

    @property
    def photos_dir(self) -> Path:
        return self.data_dir / "photos"

    @property
    def catalogue_path(self) -> Path:
        """IKEA catalogue snapshot: a separate read-only DB, replaced by upload (catalogue.py)."""
        return self.data_dir / "catalogue" / "ikea.db"

    def warn_if_insecure(self) -> None:
        if self.admin_key.get_secret_value() == DEFAULT_ADMIN_KEY:
            logger.warning("ADMIN_KEY is the insecure default; set ADMIN_KEY in production")
