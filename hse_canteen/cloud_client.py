"""Единая точка обращения к LLM.

Порядок провайдеров (первый ответивший выигрывает):
1. Ollama - локальная модель, бесплатно, без интернета и без лимитов.
2. Любой OpenAI-совместимый API (Cloud.ru и т.п.) - если заданы LLM_* в .env.

Все внешние зависимости опциональны: без них бот стартует и работает на /search.
"""

import logging
import os

import requests
# localhost не должен ходить через системный прокси/VPN
_LOCAL = requests.Session()
_LOCAL.trust_env = False

logger = logging.getLogger(__name__)


class AIUnavailable(RuntimeError):
    """Ни один ИИ-провайдер не ответил."""


# ---------------------------------------------------------------------------
# 1. OLLAMA (основной вариант для демо)
# ---------------------------------------------------------------------------

def _ollama_enabled() -> bool:
    return os.getenv("OLLAMA_ENABLED", "true").lower() != "false"


def _ollama_generate(prompt: str, json_mode: bool) -> str:
    url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    payload = {
        "model": os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0},
    }
    if json_mode:
        payload["format"] = "json"  # Ollama гарантирует валидный JSON-объект
    response = requests.post(f"{url}/api/chat", json=payload, timeout=120)
    response.raise_for_status()
    return response.json()["message"]["content"]


# ---------------------------------------------------------------------------
# 2. OpenAI-совместимый облачный API (запасной вариант)
# ---------------------------------------------------------------------------

def _openai_enabled() -> bool:
    return bool(os.getenv("LLM_API_KEY") and os.getenv("LLM_BASE_URL") and os.getenv("LLM_MODEL"))


def _openai_generate(prompt: str, json_mode: bool) -> str:
    body = {
        "model": os.getenv("LLM_MODEL"),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    response = requests.post(
        os.getenv("LLM_BASE_URL").rstrip("/") + "/chat/completions",
        headers={"Authorization": f"Bearer {os.getenv('LLM_API_KEY')}"},
        json=body,
        timeout=120,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]


# ---------------------------------------------------------------------------
# ПУБЛИЧНЫЙ API
# ---------------------------------------------------------------------------

_PROVIDERS = [
    ("ollama", _ollama_enabled, _ollama_generate),
    ("cloud-openai-compatible", _openai_enabled, _openai_generate),
]


def generate(prompt: str, json_mode: bool = False) -> str:
    """Отдать промпт модели и вернуть текст ответа."""
    errors: list[str] = []
    for name, enabled, fn in _PROVIDERS:
        if not enabled():
            continue
        try:
            text = (fn(prompt, json_mode) or "").strip()
            if text:
                logger.info("Ответ дал провайдер: %s", name)
                return text
            errors.append(f"{name}: пустой ответ")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
            logger.warning("Провайдер %s не ответил: %s", name, exc)

    if not errors:
        raise AIUnavailable(
            "ИИ не настроен. Установи Ollama и выполни `ollama pull llama3.2:3b`, "
            "либо добавь LLM_BASE_URL / LLM_MODEL / LLM_API_KEY в .env"
        )
    raise AIUnavailable("Все ИИ-провайдеры недоступны: " + " | ".join(errors))


def status() -> dict:
    """Что сейчас включено - удобно для диагностики."""
    return {name: enabled() for name, enabled, _ in _PROVIDERS}