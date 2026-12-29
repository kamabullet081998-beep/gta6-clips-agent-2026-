from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from llm_client import chat_json, configured, last_call_status


def safe_error(exc: urllib.error.HTTPError) -> str:
    try:
        payload = json.loads(exc.read().decode("utf-8", errors="replace"))
        error = payload.get("error", {}) if isinstance(payload, dict) else {}
        code = str(error.get("code") or error.get("type") or "")
        message = " ".join(str(error.get("message") or "").split())[:180]
        secret = os.getenv("LLM_API_KEY", "")
        if secret:
            message = message.replace(secret, "[REDACTED]")
        detail = ": ".join(part for part in (code, message) if part)
        return f"HTTP {exc.code}" + (f" ({detail})" if detail else " (provider returned no readable JSON detail)")
    except (ValueError, TypeError, AttributeError):
        return f"HTTP {exc.code} (provider returned no readable JSON detail)"


def check_models() -> None:
    base = os.getenv("LLM_API_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    key = os.getenv("LLM_API_KEY", "")
    model = os.getenv("LLM_MODEL", "")
    request = urllib.request.Request(
        base + "/models",
        headers={"Authorization": "Bearer " + key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
        ids = {str(item.get("id", "")) for item in data.get("data", [])}
        print(f"Groq models endpoint: OK; configured model listed: {model in ids}.")
    except urllib.error.HTTPError as exc:
        print("Groq models endpoint: " + safe_error(exc))
    except (urllib.error.URLError, TimeoutError, ValueError, TypeError):
        print("Groq models endpoint: network_error_or_invalid_response")


def main() -> None:
    if not configured():
        print("Groq smoke test: not_configured")
        return
    check_models()
    result = chat_json(
        "You are a connectivity check. Return only a JSON object with keys status and note. Set status to ok and note to connected.",
        "Return the requested connectivity confirmation.",
        timeout=45,
    )
    status = last_call_status()
    if result and result.get("status") == "ok":
        print("Groq smoke test: SUCCESS (valid JSON response received).")
    else:
        print(f"Groq smoke test: FAILED ({status}). API key is hidden.")


if __name__ == "__main__":
    main()
