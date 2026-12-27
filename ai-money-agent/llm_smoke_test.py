from __future__ import annotations

from llm_client import chat_json, configured, last_call_status


def main() -> None:
    if not configured():
        print("Groq smoke test: not_configured")
        return
    result = chat_json(
        "You are a connectivity check. Return only a JSON object with keys status and note. Set status to ok and note to connected.",
        "Return the requested connectivity confirmation.",
        timeout=45,
    )
    status = last_call_status()
    if result and result.get("status") == "ok":
        print("Groq smoke test: SUCCESS (valid JSON response received).")
    else:
        print(f"Groq smoke test: FAILED ({status}). No API key or response content was printed.")


if __name__ == "__main__":
    main()
