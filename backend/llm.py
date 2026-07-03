"""LLM wrapper with two providers:

  - "ollama"  (default): a local model server, fully free and offline. Install Ollama
                from https://ollama.com, then `ollama pull llama3.1`.
  - "anthropic" (optional): pay-as-you-go cloud fallback.

Everything else in the app calls chat() / chat_json() and neither cares which
provider is active.
"""
from __future__ import annotations

import json

import httpx

from .config import settings


# --------------------------- public interface ---------------------------
def chat(system: str, user: str, max_tokens: int = 1024, temperature: float = 0.0) -> str:
    """Single-turn completion returning plain text."""
    if settings.llm_provider == "anthropic":
        return _anthropic_chat(system, user, max_tokens, temperature)
    return _ollama_chat(system, user, max_tokens, temperature, force_json=False)


def chat_json(system: str, user: str, max_tokens: int = 1024) -> dict:
    """Completion that must return a single JSON object."""
    if settings.llm_provider == "anthropic":
        raw = _anthropic_chat(
            system + "\nRespond with ONLY a JSON object, no prose, no code fences.",
            user, max_tokens, temperature=0.0,
        )
    else:
        # Ollama can hard-constrain output to valid JSON via format="json".
        raw = _ollama_chat(system, user, max_tokens, temperature=0.0, force_json=True)
    return _parse_json(raw)


# --------------------------- Ollama (free/local) ---------------------------
def _ollama_chat(system: str, user: str, max_tokens: int, temperature: float,
                 force_json: bool) -> str:
    payload = {
        "model": settings.ollama_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "options": {"temperature": temperature, "num_predict": max_tokens},
    }
    if force_json:
        payload["format"] = "json"
    try:
        resp = httpx.post(
            f"{settings.ollama_host}/api/chat",
            json=payload,
            timeout=settings.llm_timeout,
        )
        resp.raise_for_status()
    except httpx.ConnectError as exc:
        raise RuntimeError(
            "Could not reach Ollama at "
            f"{settings.ollama_host}. Is it running? Start it and run "
            f"`ollama pull {settings.ollama_model}`."
        ) from exc
    return resp.json()["message"]["content"].strip()


# --------------------------- Anthropic (optional) ---------------------------
_client = None


def _anthropic_chat(system: str, user: str, max_tokens: int, temperature: float) -> str:
    global _client
    if _client is None:
        import anthropic

        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    resp = _client.messages.create(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        temperature=temperature,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()


# --------------------------- shared JSON parsing ---------------------------
def _parse_json(raw: str) -> dict:
    raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end != -1:
            return json.loads(raw[start : end + 1])
        raise
