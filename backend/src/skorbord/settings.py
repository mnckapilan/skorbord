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
