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
    # Storage limits (storage.py). Anyone can create a game, so no game may fill the disk. A
    # real game has 12-20 players in 3-5 teams answering a few dozen challenges in 90 minutes;
    # phones send ~300 KB photos. These leave plenty of room for that.
    max_players_per_game: int = 40
    max_teams_per_game: int = 12
    max_submissions_per_game: int = 2000
    max_photo_bytes_per_game: int = 300 * 1024 * 1024
    # Below this much free space on the data dir, new games and photos are refused, so the
    # game DB can still write.
    min_free_bytes: int = 500 * 1024 * 1024
    # Games with no activity for this long (finished or abandoned) are deleted, photos too.
    game_retention_days: float = 30
    cleanup_interval_seconds: float = 3600
    # Anyone can create a game, and the key pays for every model call: past these, answers go
    # to the host (guard.py). A normal game needs about 100 (3 teams, a dozen model-judged
    # challenges, a few tries each, up to 3 calls per price tag): 300 leaves room for a messy
    # one, and 600 an hour lets two run at once.
    judge_calls_per_game: int = 300
    judge_calls_per_hour: int = 600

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
