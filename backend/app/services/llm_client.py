"""
Provider-agnostic LLM client with ordered fallback.

Every LLM call in the app goes through ``chat_completion()``. Each call
names a *task* ("chat", "group_chat", "router", "extraction"), and the task
decides which providers are tried and in what order, e.g.::

    LLM_PROVIDERS=ollama,groq            # default for every task
    LLM_PROVIDERS_EXTRACTION=groq,ollama # override for one task

If a provider fails (connection refused, timeout, rate limit, 5xx, empty
or invalid-JSON output) the next one is tried. A provider that fails
``LLM_FAILURE_THRESHOLD`` times in a row is skipped for ``LLM_COOLDOWN_S``
seconds (a small circuit breaker), so a stopped Ollama doesn't add latency
to every request.

Providers
---------
- **ollama**: local model through Ollama's native ``/api/chat`` endpoint
  (needed for ``num_ctx``, ``keep_alive`` and ``think``, which the
  OpenAI-compatible endpoint doesn't expose).
- **groq**: hosted model through the Groq SDK.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Raised when every configured provider failed for a call."""


class _Busy(Exception):
    """Every candidate model is rate-limited right now. Fall back without
    counting it against the provider's circuit breaker (it isn't broken)."""


class _SoftFailure(Exception):
    """Bad output (empty / invalid JSON) rather than an outage.

    Triggers fallback to the next provider but does NOT count toward the
    circuit breaker, since the provider itself is healthy.
    """


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    latency_s: float


# ---------------------------------------------------------------------------
# Circuit breaker
# ---------------------------------------------------------------------------

class _CircuitBreaker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures: dict[str, int] = {}
        self._open_until: dict[str, float] = {}

    def is_available(self, name: str) -> bool:
        with self._lock:
            return time.monotonic() >= self._open_until.get(name, 0.0)

    def record_success(self, name: str) -> None:
        with self._lock:
            self._failures[name] = 0
            self._open_until.pop(name, None)

    def record_failure(self, name: str) -> None:
        with self._lock:
            count = self._failures.get(name, 0) + 1
            if count >= settings.LLM_FAILURE_THRESHOLD:
                self._open_until[name] = time.monotonic() + settings.LLM_COOLDOWN_S
                self._failures[name] = 0
                logger.warning(
                    "LLM provider '%s' failed %d times in a row; skipping it for %ds",
                    name, count, settings.LLM_COOLDOWN_S,
                )
            else:
                self._failures[name] = count


_breaker = _CircuitBreaker()


# ---------------------------------------------------------------------------
# Groq
# ---------------------------------------------------------------------------

_groq_client = None
_groq_lock = threading.Lock()


def _get_groq():
    global _groq_client
    if _groq_client is None:
        with _groq_lock:
            if _groq_client is None:
                if not settings.GROQ_API_KEY:
                    raise RuntimeError(
                        "GROQ_API_KEY is not set. Add it to your .env file; "
                        "get a free key at https://console.groq.com/keys"
                    )
                from groq import Groq

                # max_retries=0: we do our own fallback, so don't let the SDK
                # sit in its own retry/backoff loop before we can move on.
                _groq_client = Groq(
                    api_key=settings.GROQ_API_KEY,
                    timeout=settings.GROQ_TIMEOUT_S,
                    max_retries=0,
                )
    return _groq_client


def _groq_model(task: str | None = None) -> str:
    if task == "extraction" and settings.GROQ_MODEL_EXTRACTION:
        return settings.GROQ_MODEL_EXTRACTION
    return settings.GROQ_MODEL


# Rate-limit cooldowns per Groq model (free tier: ~8k tokens/minute each).
_groq_cool_until: dict[str, float] = {}
_groq_cool_lock = threading.Lock()


def _groq_candidates(task: str | None) -> list[str]:
    if task == "bulk":
        models = [m.strip() for m in settings.GROQ_MODELS_BULK.split(",") if m.strip()]
        now = time.monotonic()
        with _groq_cool_lock:
            return [m for m in models if _groq_cool_until.get(m, 0.0) <= now]
    model = _groq_model(task)
    # A retired model in the host's env (GROQ_MODEL=llama-3.3-70b-versatile)
    # would fail every call; fall back to the code's default for the setting.
    default = type(settings).model_fields["GROQ_MODEL"].default
    return [model] if model == default else [model, default]


def _retry_after_seconds(exc) -> float:
    try:
        headers = exc.response.headers
        for key in ("retry-after", "x-ratelimit-reset-tokens"):
            val = (headers.get(key) or "").strip().lower()
            if not val:
                continue
            if val.endswith("ms"):
                return float(val[:-2]) / 1000
            if "m" in val:  # e.g. "1m2.5s"
                mins, _, secs = val.partition("m")
                return float(mins) * 60 + float(secs.rstrip("s") or 0)
            return float(val.rstrip("s"))
    except Exception:
        pass
    return 20.0


def _call_groq(messages: list[dict], temperature: float, max_tokens: int, json_mode: bool, task: str | None = None) -> str:
    from groq import BadRequestError, NotFoundError, RateLimitError

    kwargs = {}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    candidates = _groq_candidates(task)
    if not candidates:
        raise _Busy("all bulk Groq models are cooling down")
    last_exc: Exception | None = None
    for model in candidates:
        try:
            response = _get_groq().chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                **kwargs,
            )
            _last_model.value = model
            return response.choices[0].message.content or ""
        except RateLimitError as exc:
            last_exc = exc
            if "request too large" in str(exc).lower():
                # Not a momentary limit: this model's per-minute cap (e.g. a 1,000
                # output-token OTPM) is below what one request asks for, so
                # retrying in 20s can never succeed. Park it for a long while.
                wait = 1800.0
                logger.warning("Groq %s can't take requests this large on this tier; skipping it for 30 min", model)
            else:
                # Honour Groq's own estimate: seconds for a per-minute limit,
                # minutes for the daily (TPD) quota.
                wait = min(max(_retry_after_seconds(exc), 2.0), 1800.0)
                logger.info("Groq %s rate-limited; cooling %.0fs", model, wait)
            with _groq_cool_lock:
                _groq_cool_until[model] = time.monotonic() + wait
            if task != "bulk":
                raise
        except NotFoundError as exc:
            last_exc = exc
            logger.error("Groq model '%s' does not exist (retired?). Fix GROQ_MODEL in the environment; "
                         "trying the next model", model)
            continue
        except BadRequestError as exc:
            # json_validate_failed: this model ran out of room or produced bad JSON.
            # In bulk mode another model may do better; elsewhere let it surface.
            if task != "bulk" or "json_validate_failed" not in str(exc):
                raise
            last_exc = exc
            logger.info("Groq %s returned invalid JSON; trying the next model", model)
    raise _Busy(f"no Groq model could take this request ({last_exc})")


# Which Groq model actually answered (per thread), for logging/LLMResult.
_last_model = threading.local()


# ---------------------------------------------------------------------------
# Ollama
# ---------------------------------------------------------------------------

_ollama_http: httpx.Client | None = None
_ollama_lock = threading.Lock()
# Flipped to True if the configured model rejects the `think` field
# (non-reasoning models such as gemma3 or llama3.2 may).
_ollama_think_unsupported = False

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def _get_ollama_http() -> httpx.Client:
    global _ollama_http
    if _ollama_http is None:
        with _ollama_lock:
            if _ollama_http is None:
                _ollama_http = httpx.Client(
                    base_url=settings.OLLAMA_BASE_URL.rstrip("/"),
                    timeout=httpx.Timeout(
                        settings.OLLAMA_TIMEOUT_S,
                        connect=settings.OLLAMA_CONNECT_TIMEOUT_S,
                    ),
                )
    return _ollama_http


def _call_ollama(messages: list[dict], temperature: float, max_tokens: int, json_mode: bool, task: str | None = None) -> str:
    global _ollama_think_unsupported

    payload: dict = {
        "model": settings.OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": settings.OLLAMA_KEEP_ALIVE,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
            "num_ctx": settings.OLLAMA_NUM_CTX,
        },
    }
    if settings.OLLAMA_NUM_GPU > 0:
        payload["options"]["num_gpu"] = settings.OLLAMA_NUM_GPU
    if json_mode:
        payload["format"] = "json"
    if not _ollama_think_unsupported:
        payload["think"] = settings.OLLAMA_THINK

    client = _get_ollama_http()
    resp = client.post("/api/chat", json=payload)

    if resp.status_code == 400 and "think" in payload and "think" in resp.text.lower():
        # Model doesn't support the `think` toggle: remember that and retry once.
        _ollama_think_unsupported = True
        payload.pop("think")
        resp = client.post("/api/chat", json=payload)

    if resp.status_code == 404:
        raise RuntimeError(
            f"Ollama model '{settings.OLLAMA_MODEL}' not found. "
            f"Run: ollama pull {settings.OLLAMA_MODEL}"
        )
    resp.raise_for_status()

    content = (resp.json().get("message") or {}).get("content") or ""
    # Older Ollama versions inline reasoning as <think>...</think>.
    return _THINK_BLOCK_RE.sub("", content).strip()


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------

_PROVIDERS: dict[str, tuple[Callable[..., str], Callable[[], str]]] = {
    "groq": (_call_groq, _groq_model),
    "ollama": (_call_ollama, lambda task=None: settings.OLLAMA_MODEL),
}


def _provider_order(task: str | None) -> list[str]:
    raw = ""
    if task:
        raw = getattr(settings, f"LLM_PROVIDERS_{task.upper()}", "") or ""
    raw = raw or settings.LLM_PROVIDERS

    order: list[str] = []
    for name in (p.strip().lower() for p in raw.split(",")):
        if not name:
            continue
        if name not in _PROVIDERS:
            logger.warning("Unknown LLM provider '%s' in config; ignoring", name)
            continue
        if name not in order:
            order.append(name)
    return order or ["groq"]


def chat_completion_ex(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 600,
    json_mode: bool = False,
    task: str | None = None,
) -> LLMResult:
    """Like ``chat_completion`` but also reports which provider answered."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    order = _provider_order(task)
    # Skip providers whose breaker is open, but if *every* one is open,
    # try them all anyway rather than failing without an attempt.
    candidates = [p for p in order if _breaker.is_available(p)] or order

    errors: list[str] = []
    for name in candidates:
        call, model_name = _PROVIDERS[name]
        started = time.monotonic()
        try:
            text = call(messages, temperature, max_tokens, json_mode, task)
            if not text.strip():
                raise _SoftFailure("empty response")
            if json_mode:
                try:
                    json.loads(text)
                except json.JSONDecodeError as e:
                    raise _SoftFailure(f"invalid JSON: {e}")
        except _Busy as e:
            errors.append(f"{name}: busy ({e})")
            logger.info("LLM %s busy for task=%s; trying next", name, task)
            continue
        except _SoftFailure as e:
            errors.append(f"{name}: {e}")
            logger.warning("LLM %s/%s gave unusable output for task=%s (%s); trying next",
                           name, model_name(task), task, e)
            continue
        except Exception as e:
            _breaker.record_failure(name)
            errors.append(f"{name}: {type(e).__name__}: {e}")
            logger.warning("LLM %s/%s failed for task=%s (%s: %s); trying next",
                           name, model_name(task), task, type(e).__name__, e)
            continue

        _breaker.record_success(name)
        latency = time.monotonic() - started
        if name != order[0]:
            logger.info("LLM fallback: task=%s answered by %s after %s failed",
                        task, name, ", ".join(order[: order.index(name)]))
        logger.info("LLM task=%s provider=%s model=%s latency=%.2fs",
                    task, name, model_name(task), latency)
        used = getattr(_last_model, "value", None) if name == "groq" else None
        return LLMResult(text=text, provider=name, model=used or model_name(task), latency_s=latency)

    raise LLMError("All LLM providers failed. " + " | ".join(errors))


def warm_up_local() -> None:
    """Load the Ollama model into memory ahead of the first chat (no-op if Ollama isn't in use)."""
    names = {p.strip().lower() for p in settings.LLM_PROVIDERS.split(",")}
    if "ollama" not in names:
        return
    try:
        _call_ollama([{"role": "user", "content": "hi"}], 0.0, 1, False)
        logger.info("Local model ready (%s)", settings.OLLAMA_MODEL)
    except Exception as exc:
        logger.warning("Local model warm-up skipped: %s", exc)


def chat_completion(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.7,
    max_tokens: int = 600,
    json_mode: bool = False,
    task: str | None = None,
) -> str:
    """Drop-in replacement for the old ``groq_client.chat_completion``."""
    return chat_completion_ex(
        system_prompt, user_prompt, temperature, max_tokens, json_mode, task
    ).text
