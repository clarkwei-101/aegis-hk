# -*- coding: utf-8 -*-
"""Model-agnostic LLM abstraction for Aegis HK.

Design goals, in priority order:

1. **Never break the pipeline.**  Every failure mode degrades to a ``None``
   result rather than raising, so the rule-only path always remains viable.
2. **Model portability.**  Hong Kong government and carrier procurement
   increasingly requires model portability and non-US model options, so the
   provider is selected by configuration rather than hard-coded.
3. **Local by default.**  The default backend is a local Ollama instance, so
   scam conversations and victim material never leave the machine — a
   requirement under PDPO and a decisive criterion for HK government buyers.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

import httpx

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_OPENAI_URL = "http://127.0.0.1:8000"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"
DEFAULT_OPENAI_MODEL = "deepseek-v4-flash"
#: Generous by default: the first request after a cold start has to load the
#: model into memory, which routinely takes 30-60s on Apple Silicon.
DEFAULT_TIMEOUT = 90.0
DEFAULT_TEMPERATURE = 0.7


class LLMUnavailable(RuntimeError):
    """Raised when the configured LLM backend cannot be reached."""


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None or not str(value).strip():
        return default
    return str(value).strip()


def _env_float(name: str, default: float) -> float:
    raw = _env(name, str(default))
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    return raw in {"1", "true", "yes", "on"}


@dataclass
class LLMConfig:
    """Runtime configuration for the LLM adapter."""

    backend: str = "ollama"
    url: str = DEFAULT_OLLAMA_URL
    model: str = DEFAULT_OLLAMA_MODEL
    timeout: float = DEFAULT_TIMEOUT
    temperature: float = DEFAULT_TEMPERATURE
    #: Whether reasoning models should keep their "thinking" phase enabled.
    #: Off by default: the decoy personas need short, in-character replies and
    #: a thinking phase would swallow the whole token budget.
    thinking: bool = False

    @classmethod
    def from_env(cls) -> "LLMConfig":
        """Build a config from the environment.

        The backend decides which URL and model defaults apply.  ``AEGIS_LLM_URL``
        overrides both and is the recommended knob, because a single variable
        works for either backend; the legacy ``AEGIS_OLLAMA_URL`` /
        ``AEGIS_OLLAMA_MODEL`` names are still honoured for the Ollama backend
        so existing setups keep working.
        """
        backend = _env("AEGIS_LLM_BACKEND", "ollama").lower()
        if backend == "ollama":
            default_url = DEFAULT_OLLAMA_URL
            default_model = DEFAULT_OLLAMA_MODEL
        else:
            default_url = DEFAULT_OPENAI_URL
            default_model = DEFAULT_OPENAI_MODEL

        url = _env("AEGIS_LLM_URL", default_url)
        model = _env("AEGIS_LLM_MODEL", default_model)
        if backend == "ollama":
            # Legacy Ollama-specific names take precedence for that backend.
            url = _env("AEGIS_OLLAMA_URL", url)
            model = _env("AEGIS_OLLAMA_MODEL", model)
        else:
            url = _env("AEGIS_OPENAI_URL", url)
            model = _env("AEGIS_OPENAI_MODEL", model)

        return cls(
            backend=backend,
            url=url,
            model=model,
            timeout=_env_float("AEGIS_LLM_TIMEOUT", DEFAULT_TIMEOUT),
            temperature=_env_float("AEGIS_LLM_TEMPERATURE", DEFAULT_TEMPERATURE),
            thinking=_env_bool("AEGIS_LLM_THINKING", False),
        )


class LLMClient:
    """A thin, defensive chat client over a local (or hosted) LLM."""

    def __init__(self, config: LLMConfig | None = None) -> None:
        self.config = config or LLMConfig.from_env()

    # -- health ------------------------------------------------------------

    def health(self) -> dict[str, Any]:
        """Report reachability without ever raising."""
        info: dict[str, Any] = {
            "backend": self.config.backend,
            "model": self.config.model,
            "url": self.config.url,
            "available": False,
            "error": None,
        }
        try:
            with httpx.Client(timeout=min(self.config.timeout, 5.0)) as client:
                if self.config.backend == "ollama":
                    response = client.get(f"{self.config.url}/api/tags")
                    response.raise_for_status()
                    payload = response.json()
                    models = [m.get("name", "") for m in payload.get("models", [])]
                    info["available"] = True
                    info["models"] = models
                    if self.config.model and models:
                        info["model_present"] = any(
                            name == self.config.model
                            or name.startswith(f"{self.config.model}:")
                            for name in models
                        )
                else:
                    response = client.get(f"{self.config.url.rstrip('/')}/v1/models")
                    response.raise_for_status()
                    payload = response.json()
                    models = [
                        str(m.get("id") or m.get("name") or "")
                        for m in (payload.get("data") or [])
                    ]
                    info["available"] = True
                    info["models"] = models
                    if self.config.model and models:
                        info["model_present"] = self.config.model in models
        except Exception as exc:  # noqa: BLE001 - health must never raise
            info["error"] = f"{type(exc).__name__}: {exc}"
        return info

    # -- chat --------------------------------------------------------------

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """Run a chat completion and return the assistant text.

        Raises :class:`LLMUnavailable` when the backend cannot be reached or
        returns nothing usable.
        """
        temp = self.config.temperature if temperature is None else temperature
        try:
            with httpx.Client(timeout=self.config.timeout) as client:
                if self.config.backend == "ollama":
                    text = self._chat_ollama(client, messages, json_mode, temp, max_tokens)
                else:
                    text = self._chat_openai(client, messages, json_mode, temp, max_tokens)
        except LLMUnavailable:
            raise
        except Exception as exc:  # noqa: BLE001 - normalised into LLMUnavailable
            raise LLMUnavailable(f"{type(exc).__name__}: {exc}") from exc

        if not text or not text.strip():
            raise LLMUnavailable("empty response from LLM backend")
        return text.strip()

    def _chat_ollama(
        self,
        client: httpx.Client,
        messages: list[dict[str, str]],
        json_mode: bool,
        temperature: float,
        max_tokens: int | None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if max_tokens:
            payload["options"]["num_predict"] = max_tokens
        if json_mode:
            payload["format"] = "json"
        if self.config.thinking:
            # Reasoning models (e.g. qwen3) emit a "thinking" field and spend
            # the whole token budget on it, returning an empty "content".
            # Leaving it on is right for hard reasoning; it is wrong for the
            # short persona replies this app needs.
            payload["think"] = True
        else:
            payload["think"] = False
        response = client.post(f"{self.config.url.rstrip('/')}/api/chat", json=payload)
        response.raise_for_status()
        data = response.json()
        message = data.get("message") or {}
        content = str(message.get("content") or "")
        if not content.strip():
            # The model may have answered only inside its reasoning trace.
            thinking = str(message.get("thinking") or "")
            if thinking.strip():
                return thinking.strip()
        return content

    def _chat_openai(
        self,
        client: httpx.Client,
        messages: list[dict[str, str]],
        json_mode: bool,
        temperature: float,
        max_tokens: int | None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        response = client.post(f"{self.config.url.rstrip('/')}/v1/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            return ""
        message = choices[0].get("message") or {}
        return str(message.get("content") or "")

    # -- structured output -------------------------------------------------

    def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
    ) -> dict[str, Any] | None:
        """Return parsed JSON, or ``None`` on any failure."""
        raw = self.chat(messages, json_mode=True, max_tokens=max_tokens)
        return extract_json(raw)


def extract_json(raw: str) -> dict[str, Any] | None:
    """Best-effort extraction of a JSON object from an LLM response."""
    if not raw:
        return None
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        try:
            parsed = json.loads(text)
        except (ValueError, TypeError):
            return None
        return parsed if isinstance(parsed, dict) else None
    candidate = text[start : end + 1]
    try:
        parsed = json.loads(candidate)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


_CLIENT: LLMClient | None = None


def get_client() -> LLMClient:
    """Process-wide LLM client singleton."""
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = LLMClient()
    return _CLIENT


def llm_available() -> bool:
    """Cheap boolean check that the backend is reachable."""
    return bool(get_client().health().get("available"))


def safe_chat_json(
    messages: list[dict[str, str]],
    *,
    max_tokens: int | None = None,
) -> dict[str, Any] | None:
    """Call the LLM and parse JSON, returning ``None`` instead of raising."""
    try:
        return get_client().chat_json(messages, max_tokens=max_tokens)
    except Exception:  # noqa: BLE001 - deliberate: degrade to rules-only
        return None


def safe_chat(
    messages: list[dict[str, str]],
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> str | None:
    """Call the LLM, returning ``None`` instead of raising."""
    try:
        return get_client().chat(
            messages, temperature=temperature, max_tokens=max_tokens
        )
    except Exception:  # noqa: BLE001 - deliberate: degrade to rules-only
        return None


__all__ = [
    "DEFAULT_OLLAMA_MODEL",
    "DEFAULT_OLLAMA_URL",
    "LLMClient",
    "LLMConfig",
    "LLMUnavailable",
    "extract_json",
    "get_client",
    "llm_available",
    "safe_chat",
    "safe_chat_json",
]
