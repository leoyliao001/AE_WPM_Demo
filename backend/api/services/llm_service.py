"""LLM client used by Pulse Assistant (migration chatbot).

Two providers are supported; ``LLM_PROVIDER`` in the project root .env selects one:

    dify    — Dify "Pulse Assistant" Chatflow.
    openai  — Legacy OpenAI-compatible /chat/completions endpoint. Kept on purpose
              so Pulse Assistant can be switched back without code changes.
    disabled — Pauses Pulse Assistant: no project data is read and no external
              request is made. Takes effect on the next question (no restart).
    (unset) — Falls back to "openai" for backward compatibility.

Dify config:
    PULSE_DIFY_API_URL — Dify service API base, e.g. https://service-dify-devs.maersk.io/v1
    PULSE_DIFY_API_KEY — API key of the Pulse Assistant app (Dify → API Access)
    The Chatflow must expose a paragraph input named ``instructions`` that its LLM
    node uses as the system prompt. All system messages are sent there; the
    conversation history and the current question are sent as the query. Every
    call is stateless (no conversation_id) because the caller manages history.

Legacy OpenAI-compatible config (used when LLM_PROVIDER=openai):
    LLM_API_URL     — base URL of the chat completions endpoint
    LLM_API_KEY     — API key
    LLM_MODEL_NAME  — model identifier

Shared network config (both providers):
    LLM_SSL_VERIFY  — true|false (default true). Set false behind corporate SSL proxy.
    LLM_CA_BUNDLE   — optional path to a custom CA PEM (also accepts project-root combined-ca.pem)
    LLM_HTTP_PROXY / HTTP_PROXY / HTTPS_PROXY — corporate outbound proxy
      (needed when Django runs as LocalSystem and cannot use the interactive user's IE proxy)

To switch back to the legacy provider: set LLM_PROVIDER=openai, make sure the
LLM_API_* values are valid, then restart the AE_WPM service.
"""

from __future__ import annotations

import os
from pathlib import Path

import requests
import urllib3

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_PATH = _PROJECT_ROOT / ".env"
_DEFAULT_CA_BUNDLE = _PROJECT_ROOT / "combined-ca.pem"


def _load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    if not _ENV_PATH.exists():
        return env
    for line in _ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        env[k.strip()] = v.strip().strip("'\"")
    return env


def _load_config() -> tuple[str, str, str]:
    """Legacy OpenAI-compatible provider config."""
    env = _load_env()

    api_url = (env.get("LLM_API_URL") or "").rstrip("/")
    api_key = env.get("LLM_API_KEY") or ""
    model = env.get("LLM_MODEL_NAME") or ""

    if not api_url:
        raise ValueError(f"LLM_API_URL not set in {_ENV_PATH}")
    if not api_key:
        raise ValueError(f"LLM_API_KEY not set in {_ENV_PATH}")
    if not model:
        raise ValueError(f"LLM_MODEL_NAME not set in {_ENV_PATH}")

    return api_url, api_key, model


def _resolve_ssl_verify(env: dict[str, str]):
    """Return requests `verify` value: False | CA path | True."""
    verify_raw = (env.get("LLM_SSL_VERIFY") or "true").strip().lower()
    if verify_raw in {"0", "false", "no", "off"}:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        return False

    ca_override = (env.get("LLM_CA_BUNDLE") or "").strip()
    if ca_override:
        ca_path = Path(ca_override)
        if not ca_path.is_absolute():
            ca_path = _PROJECT_ROOT / ca_path
        if ca_path.exists():
            return str(ca_path)
        raise ValueError(f"LLM_CA_BUNDLE not found: {ca_path}")

    if _DEFAULT_CA_BUNDLE.exists():
        return str(_DEFAULT_CA_BUNDLE)

    return True


def _resolve_proxies(env: dict[str, str]) -> dict[str, str] | None:
    """Corporate proxy for LocalSystem / service accounts (no HKCU IE proxy)."""
    proxy = (
        (env.get("LLM_HTTP_PROXY") or "").strip()
        or (env.get("HTTPS_PROXY") or "").strip()
        or (env.get("HTTP_PROXY") or "").strip()
        or (os.environ.get("HTTPS_PROXY") or "").strip()
        or (os.environ.get("HTTP_PROXY") or "").strip()
    )
    if not proxy:
        return None
    return {"http": proxy, "https": proxy}


PROVIDER_DIFY = "dify"
PROVIDER_OPENAI = "openai"
PROVIDER_DISABLED = "disabled"
_DIFY_USER = "wpm-pulse-backend"
_JSON_ONLY_INSTRUCTION = "Respond with ONLY a valid JSON object."


def _provider(env: dict[str, str]) -> str:
    provider = (env.get("LLM_PROVIDER") or PROVIDER_OPENAI).strip().lower()
    if provider not in {PROVIDER_DIFY, PROVIDER_OPENAI, PROVIDER_DISABLED}:
        raise ValueError(f"Unsupported LLM_PROVIDER '{provider}' in {_ENV_PATH}")
    return provider


class LlmDisabledError(RuntimeError):
    """Raised when LLM_PROVIDER=disabled."""


def is_disabled() -> bool:
    return _provider(_load_env()) == PROVIDER_DISABLED


def chat_completion(messages: list[dict], *, json_mode: bool = False) -> str:
    """Send messages to the configured LLM provider and return the reply text.

    Args:
        messages: Standard OpenAI messages list [{"role": ..., "content": ...}].
        json_mode: When True, asks for a JSON object reply.
    """
    env = _load_env()
    provider = _provider(env)
    if provider == PROVIDER_DISABLED:
        raise LlmDisabledError("Pulse Assistant is paused (LLM_PROVIDER=disabled)")
    if provider == PROVIDER_DIFY:
        return _dify_chat_completion(env, messages, json_mode=json_mode)
    return _openai_chat_completion(env, messages, json_mode=json_mode)


def _load_dify_config(env: dict[str, str]) -> tuple[str, str]:
    api_url = (env.get("PULSE_DIFY_API_URL") or "").rstrip("/")
    api_key = env.get("PULSE_DIFY_API_KEY") or ""
    if not api_url:
        raise ValueError(f"PULSE_DIFY_API_URL not set in {_ENV_PATH}")
    if not api_key:
        raise ValueError(f"PULSE_DIFY_API_KEY not set in {_ENV_PATH}")
    return api_url, api_key


def _dify_payload(messages: list[dict], *, json_mode: bool) -> dict:
    system_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
    if json_mode:
        system_parts.append(_JSON_ONLY_INSTRUCTION)

    dialogue = [m for m in messages if m.get("role") in {"user", "assistant"}]
    if not dialogue or dialogue[-1]["role"] != "user":
        raise ValueError("The last chat message must come from the user")

    question = dialogue[-1]["content"]
    earlier = dialogue[:-1]
    if earlier:
        transcript = "\n\n".join(
            f"{'User' if m['role'] == 'user' else 'Assistant'}: {m['content']}" for m in earlier
        )
        query = f"Conversation so far:\n{transcript}\n\nCurrent user message:\n{question}"
    else:
        query = question

    return {
        "inputs": {"instructions": "\n\n".join(system_parts)},
        "query": query,
        "response_mode": "blocking",
        "user": _DIFY_USER,
    }


def _dify_chat_completion(env: dict[str, str], messages: list[dict], *, json_mode: bool) -> str:
    api_url, api_key = _load_dify_config(env)
    response = requests.post(
        f"{api_url}/chat-messages",
        json=_dify_payload(messages, json_mode=json_mode),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        verify=_resolve_ssl_verify(env),
        proxies=_resolve_proxies(env),
        timeout=120,
    )

    if not response.ok:
        raise RuntimeError(
            f"Dify API error {response.status_code}: {response.text[:500]}"
        )

    answer = response.json().get("answer")
    if not isinstance(answer, str):
        raise RuntimeError("Dify API response did not include an answer")
    return answer


def _openai_chat_completion(env: dict[str, str], messages: list[dict], *, json_mode: bool) -> str:
    """Legacy provider (LLM_PROVIDER=openai). Kept for switching back."""
    api_url, api_key, model = _load_config()

    payload: dict = {
        "model": model,
        "messages": messages,
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    verify = _resolve_ssl_verify(env)
    proxies = _resolve_proxies(env)

    response = requests.post(
        f"{api_url}/chat/completions",
        json=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        verify=verify,
        proxies=proxies,
        timeout=120,
    )

    if not response.ok:
        raise RuntimeError(
            f"LLM API error {response.status_code}: {response.text[:500]}"
        )

    return response.json()["choices"][0]["message"]["content"]
