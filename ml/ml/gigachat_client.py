"""HTTP-клиент GigaChat API без внешних SDK-зависимостей.

Работает поверх стандартного urllib + ssl:
- получает и кэширует OAuth2 access_token (обновляет за 60 сек до истечения);
- ограничивает параллельность через Semaphore (для GIGACHAT_API_PERS лимит 1 поток);
- повторяет запрос при 401 (перевыпуск токена), 429 и 5xx с backoff.
"""

from __future__ import annotations

import json
import logging
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from typing import Any

from ml.ml.config import MLConfig
from ml.ml.metrics import estimate_cost_rub

logger = logging.getLogger(__name__)


class GigaChatError(RuntimeError):
    """Базовая ошибка взаимодействия с GigaChat API."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass
class ChatResult:
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_rub: float
    latency_ms: float
    finish_reason: str | None = None


def _build_ssl_context(verify_ssl: bool, ca_bundle: str) -> ssl.SSLContext:
    if not verify_ssl:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    if ca_bundle:
        return ssl.create_default_context(cafile=ca_bundle)
    return ssl.create_default_context()


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Извлекает JSON-объект из ответа модели (включая случаи с ```json ... ```)."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        parsed = json.loads(text[start : end + 1])

    if not isinstance(parsed, dict):
        raise ValueError("LLM response root must be a JSON object")
    return parsed


class GigaChatClient:
    """Клиент для запросов к GigaChat Chat Completions."""

    def __init__(self, config: MLConfig) -> None:
        if not config.is_gigachat_configured:
            raise ValueError("GIGACHAT_AUTH_KEY is not configured")
        self.config = config
        self._ssl_ctx = _build_ssl_context(config.gigachat_verify_ssl, config.gigachat_ca_bundle)
        self._token_lock = threading.Lock()
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0
        self._semaphore = threading.Semaphore(config.max_concurrency)

    def _http_post(
        self,
        url: str,
        *,
        data: bytes,
        headers: dict[str, str],
        timeout_s: float,
    ) -> dict[str, Any]:
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout_s, context=self._ssl_ctx) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            raise GigaChatError(f"HTTP {exc.code} from {url}: {err_body}", status_code=exc.code) from exc
        except urllib.error.URLError as exc:
            raise GigaChatError(f"Network error calling {url}: {exc.reason}") from exc
        except TimeoutError as exc:
            raise GigaChatError(f"Timeout calling {url} ({timeout_s}s)") from exc

    def _fetch_token(self) -> tuple[str, float]:
        payload = urllib.parse.urlencode({"scope": self.config.gigachat_scope}).encode("utf-8")
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
            "RqUID": str(uuid.uuid4()),
            "Authorization": f"Basic {self.config.gigachat_auth_key}",
        }
        data = self._http_post(
            self.config.gigachat_oauth_url,
            data=payload,
            headers=headers,
            timeout_s=min(self.config.timeout_s, 10.0),
        )
        token = data.get("access_token")
        if not token:
            raise GigaChatError("OAuth response does not contain access_token")

        # GigaChat возвращает expires_at в миллисекундах Unix epoch (срок жизни ~30 мин)
        expires_raw = data.get("expires_at")
        if isinstance(expires_raw, (int, float)) and expires_raw > 1e12:
            expires_at = float(expires_raw) / 1000.0
        elif isinstance(expires_raw, (int, float)) and expires_raw > 0:
            expires_at = float(expires_raw)
        else:
            expires_at = time.time() + 1800.0
        return str(token), expires_at

    def get_access_token(self, *, force_refresh: bool = False) -> str:
        with self._token_lock:
            now = time.time()
            if not force_refresh and self._access_token and now < (self._token_expires_at - 60.0):
                return self._access_token
            token, expires_at = self._fetch_token()
            self._access_token = token
            self._token_expires_at = expires_at
            return token

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> ChatResult:
        target_model = model or self.config.gigachat_model
        body = json.dumps(
            {
                "model": target_model,
                "messages": messages,
                "temperature": self.config.temperature if temperature is None else temperature,
                "max_tokens": self.config.max_tokens_response if max_tokens is None else max_tokens,
                "stream": False,
                "profanity_check": False,
            },
            ensure_ascii=False,
        ).encode("utf-8")

        url = f"{self.config.gigachat_base_url}/chat/completions"
        last_exc: Exception | None = None

        with self._semaphore:
            force_refresh = False
            for attempt in range(self.config.max_retries + 1):
                started = time.perf_counter()
                try:
                    token = self.get_access_token(force_refresh=force_refresh)
                    force_refresh = False
                    headers = {
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "Authorization": f"Bearer {token}",
                        "X-Request-ID": str(uuid.uuid4()),
                    }
                    if self.config.gigachat_client_id:
                        headers["X-Client-ID"] = self.config.gigachat_client_id

                    raw = self._http_post(
                        url,
                        data=body,
                        headers=headers,
                        timeout_s=self.config.timeout_s,
                    )
                    latency_ms = round((time.perf_counter() - started) * 1000, 2)
                    choice = raw["choices"][0]
                    content = str(choice["message"]["content"])
                    usage = raw.get("usage") or {}
                    prompt_tokens = int(usage.get("prompt_tokens", 0))
                    completion_tokens = int(usage.get("completion_tokens", 0))
                    total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens))
                    return ChatResult(
                        content=content,
                        model=str(raw.get("model", target_model)),
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        estimated_cost_rub=estimate_cost_rub(target_model, total_tokens),
                        latency_ms=latency_ms,
                        finish_reason=choice.get("finish_reason"),
                    )
                except GigaChatError as exc:
                    last_exc = exc
                    if exc.status_code == 401 and attempt < self.config.max_retries:
                        logger.warning("GigaChat 401 — обновляем OAuth-токен (попытка %d)", attempt + 1)
                        force_refresh = True
                        continue
                    if exc.status_code in {429, 500, 502, 503, 504} and attempt < self.config.max_retries:
                        delay = 0.6 * (2**attempt)
                        logger.warning("GigaChat HTTP %s — повтор через %.1fs", exc.status_code, delay)
                        time.sleep(delay)
                        continue
                    raise
                except (KeyError, IndexError, json.JSONDecodeError) as exc:
                    raise GigaChatError(f"Unexpected GigaChat response schema: {exc}") from exc

        raise GigaChatError(f"GigaChat request failed after retries: {last_exc}")
