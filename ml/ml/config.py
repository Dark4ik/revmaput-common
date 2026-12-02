"""Конфигурация ML-модуля из переменных окружения и локального .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: Path | None = None, *, override: bool = False) -> Path | None:
    """Подгружает переменные из .env без внешних зависимостей (python-dotenv не нужен)."""
    candidates = [path] if path is not None else [
        Path.cwd() / ".env",
        Path(__file__).resolve().parents[1] / ".env",
    ]
    for env_file in candidates:
        if env_file is None or not env_file.is_file():
            continue
        for raw_line in env_file.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[len("export ") :].strip()
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip()
            if not key:
                continue
            if len(val) >= 2 and val[0] == val[-1] and val[0] in {'"', "'"}:
                val = val[1:-1]
            elif " #" in val:
                val = val.split(" #", 1)[0].strip()
            if override or key not in os.environ or not os.environ[key].strip():
                os.environ[key] = val
        return env_file
    return None


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class MLConfig:
    # GigaChat API (авторизация через Basic Auth -> OAuth2)
    gigachat_auth_key: str = ""
    gigachat_client_id: str = ""
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_oauth_url: str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    gigachat_base_url: str = "https://api.giga.chat/v1"
    gigachat_model: str = "GigaChat-2-Pro"
    gigachat_verify_ssl: bool = True
    gigachat_ca_bundle: str = ""

    # Ограничения по задержке, потокам и бюджету
    timeout_s: float = 15.0
    max_retries: int = 2
    max_concurrency: int = 1  # Для GIGACHAT_API_PERS действует лимит 1 поток
    max_tokens_response: int = 700
    temperature: float = 0.2
    daily_token_limit: int = 500_000
    daily_cost_limit_rub: float = 300.0
    freemium_mode: bool = True

    @property
    def is_gigachat_configured(self) -> bool:
        return bool(self.gigachat_auth_key.strip())

    @classmethod
    def from_env(cls, *, load_env_file: bool = True) -> "MLConfig":
        if load_env_file:
            load_dotenv()
        return cls(
            gigachat_auth_key=os.getenv("GIGACHAT_AUTH_KEY", "").strip(),
            gigachat_client_id=os.getenv("GIGACHAT_CLIENT_ID", "").strip(),
            gigachat_scope=os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS").strip() or "GIGACHAT_API_PERS",
            gigachat_oauth_url=os.getenv(
                "GIGACHAT_OAUTH_URL",
                "https://ngw.devices.sberbank.ru:9443/api/v2/oauth",
            ).strip(),
            gigachat_base_url=os.getenv(
                "GIGACHAT_BASE_URL",
                "https://api.giga.chat/v1",
            ).strip().rstrip("/"),
            gigachat_model=os.getenv("GIGACHAT_MODEL", "GigaChat-2-Pro").strip() or "GigaChat-2-Pro",
            gigachat_verify_ssl=_env_bool("GIGACHAT_VERIFY_SSL", True),
            gigachat_ca_bundle=os.getenv("GIGACHAT_CA_BUNDLE", "").strip(),
            timeout_s=_env_float("ML_TIMEOUT_S", 15.0),
            max_retries=_env_int("ML_MAX_RETRIES", 2),
            max_concurrency=max(1, _env_int("ML_MAX_CONCURRENCY", 1)),
            max_tokens_response=_env_int("ML_MAX_TOKENS", 700),
            temperature=_env_float("ML_TEMPERATURE", 0.2),
            daily_token_limit=_env_int("ML_DAILY_TOKEN_LIMIT", 500_000),
            daily_cost_limit_rub=_env_float("ML_DAILY_COST_LIMIT_RUB", 300.0),
            freemium_mode=_env_bool("ML_FREEMIUM_MODE", True),
        )
