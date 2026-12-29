from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

LAST_CALL_STATUS = "not_called"


def last_call_status() -> str:
    return LAST_CALL_STATUS


def configured() -> bool:
    return bool(os.getenv("LLM_API_KEY") and os.getenv("LLM_MODEL") and os.getenv("LLM_API_BASE_URL"))


def chat_json(system: str, user: str, timeout: int = 45) -> dict[str, Any] | None:
    """Call an OpenAI-compatible chat-completions endpoint; never logs secrets."""
    global LAST_CALL_STATUS
    if not configured():
        LAST_CALL_STATUS = "not_configured"
        return None
    LAST_CALL_STATUS = "request_started"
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
        if isinstance(parsed, dict):
            LAST_CALL_STATUS = "success"
            return parsed
        LAST_CALL_STATUS = "invalid_json_object"
        return None
    except urllib.error.HTTPError as exc:
        # Keep only the provider's diagnostic message; never print credentials.
        try:
            error_body = json.loads(exc.read().decode("utf-8", errors="replace"))
            error_obj = error_body.get("error", {}) if isinstance(error_body, dict) else {}
            error_code = str(error_obj.get("code") or error_obj.get("type") or "")
            error_message = str(error_obj.get("message") or "")
            secret = os.environ.get("LLM_API_KEY", "")
            if secret:
                error_message = error_message.replace(secret, "[REDACTED]")
            error_message = " ".join(error_message.split())[:240]
            detail = ":".join(x for x in (error_code, error_message) if x)
        except (ValueError, TypeError, AttributeError):
            detail = ""
        LAST_CALL_STATUS = f"http_error_{exc.code}" + (f" ({detail})" if detail else "")
        return None
    except urllib.error.URLError:
        LAST_CALL_STATUS = "network_error"
        return None
    except TimeoutError:
        LAST_CALL_STATUS = "timeout"
        return None
    except (KeyError, IndexError, ValueError, TypeError):
        LAST_CALL_STATUS = "invalid_response"
        return None
