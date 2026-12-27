from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


def configured() -> bool:
    return bool(os.getenv("LLM_API_KEY") and os.getenv("LLM_MODEL") and os.getenv("LLM_API_BASE_URL"))


def chat_json(system: str, user: str, timeout: int = 45) -> dict[str, Any] | None:
    """Call an OpenAI-compatible chat-completions endpoint; never logs secrets."""
    if not configured():
        return None
    base = os.environ["LLM_API_BASE_URL"].rstrip("/")
    endpoint = base if base.endswith("/chat/completions") else base + "/chat/completions"
    payload = {
        "model": os.environ["LLM_MODEL"],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + os.environ["LLM_API_KEY"],
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        raw = body["choices"][0]["message"]["content"]
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, TypeError):
        return None
