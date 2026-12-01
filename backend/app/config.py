from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ConfigurationError(ValueError):
    """Raised when local configuration is invalid."""


@dataclass(frozen=True)
class Settings:
    quiz_batch_size: int
    card_score_cooldown_minutes: int
    content_db_path: Path
    user_db_path: Path
    app_env: str = "development"
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1")
    admin_username: str | None = None

    # Transitional read-only aliases keep local test helpers and third-party
    # scripts working while all runtime configuration uses USER_DB_PATH.
    @property
    def progress_db_path(self) -> Path:
        return self.user_db_path

    @property
    def accounts_db_path(self) -> Path:
        return self.user_db_path

    @property
    def cookie_secure(self) -> bool:
        return self.app_env == "production"


def _read_dotenv(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def load_settings(env: dict[str, str] | None = None) -> Settings:
    """Load local settings, with environment variables overriding `.env`."""
    dotenv_values = _read_dotenv(PROJECT_ROOT / ".env")
    environment = os.environ if env is None else env
    raw_batch_size = environment.get("QUIZ_BATCH_SIZE", dotenv_values.get("QUIZ_BATCH_SIZE", "20"))
    raw_cooldown_minutes = environment.get(
        "CARD_SCORE_COOLDOWN_MINUTES", dotenv_values.get("CARD_SCORE_COOLDOWN_MINUTES", "15")
    )

    try:
        quiz_batch_size = int(raw_batch_size)
    except (TypeError, ValueError) as error:
        raise ConfigurationError("QUIZ_BATCH_SIZE must be a positive integer") from error
    if quiz_batch_size <= 0:
        raise ConfigurationError("QUIZ_BATCH_SIZE must be a positive integer")
    try:
        card_score_cooldown_minutes = int(raw_cooldown_minutes)
    except (TypeError, ValueError) as error:
        raise ConfigurationError("CARD_SCORE_COOLDOWN_MINUTES must be a non-negative integer") from error
    if card_score_cooldown_minutes < 0:
        raise ConfigurationError("CARD_SCORE_COOLDOWN_MINUTES must be a non-negative integer")
    content_db_path = environment.get("CONTENT_DB_PATH", dotenv_values.get("CONTENT_DB_PATH", "data/content.sqlite"))
    user_db_path = environment.get("USER_DB_PATH", dotenv_values.get("USER_DB_PATH", "data/users.sqlite"))
    app_env = environment.get("APP_ENV", dotenv_values.get("APP_ENV", "development")).lower()
    if app_env not in {"development", "production"}:
        raise ConfigurationError("APP_ENV must be development or production")
    raw_allowed_hosts = environment.get("ALLOWED_HOSTS", dotenv_values.get("ALLOWED_HOSTS", "localhost,127.0.0.1"))
    allowed_hosts = tuple(host.strip() for host in raw_allowed_hosts.split(",") if host.strip())
    if not allowed_hosts:
        raise ConfigurationError("ALLOWED_HOSTS must contain at least one hostname")
    admin_username = environment.get("ADMIN_USERNAME", dotenv_values.get("ADMIN_USERNAME", "")).strip() or None
    return Settings(
        quiz_batch_size=quiz_batch_size,
        card_score_cooldown_minutes=card_score_cooldown_minutes,
        content_db_path=PROJECT_ROOT / content_db_path,
        user_db_path=PROJECT_ROOT / user_db_path,
        app_env=app_env,
        allowed_hosts=allowed_hosts,
        admin_username=admin_username,
    )
