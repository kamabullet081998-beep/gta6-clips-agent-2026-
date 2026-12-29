from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.telegram.org/bot{}"
RESULTS = Path(__file__).resolve().parent / "agent_results.json"


def telegram(method: str, token: str, payload: dict | None = None) -> dict:
    url = API.format(token) + "/" + method
    data = urllib.parse.urlencode(payload or {}).encode()
    request = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Never print the request URL: it contains the bot token.
        raise RuntimeError(f"Telegram HTTP {exc.code}") from None
    if not result.get("ok"):
        raise RuntimeError("Telegram API returned an unsuccessful response")
    return result


def find_chat_id(token: str) -> int | None:
    updates = telegram("getUpdates", token, {"limit": 100, "timeout": 0}).get("result", [])
    for update in reversed(updates):
        message = update.get("message") or update.get("edited_message") or update.get("channel_post") or {}
        chat = message.get("chat") or {}
        text = (message.get("text") or "").strip()
        if chat.get("type") == "private" and (text.startswith("/start") or text):
            return int(chat["id"])
    return None


def make_report() -> str:
    if not RESULTS.exists():
        return "AI Money Agent: сканирование завершилось, но файл отчёта не найден. Проверь GitHub Actions."
    try:
        data = json.loads(RESULTS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "AI Money Agent: не удалось прочитать отчёт. Проверь GitHub Actions."
    items = data.get("results") or []
    lines = [
        "🤖 AI Money Agent — отчёт FL.ru",
        f"Найдено проектов: {data.get('total_leads', len(items))}",
        f"На проверку: {data.get('ready_for_human_review', 0)}",
        f"Особая проверка: {data.get('manual_review', 0)}",
        f"Режим ИИ: {data.get('mode', 'неизвестен')}",
        "",
    ]
    for item in items[:5]:
        title = str(item.get("title") or "Без названия").replace("\\n", " ")[:110]
        score = item.get("score", "?")
        risk = item.get("risk", "не определён")
        url = str(item.get("url") or "")
        lines.append(f"• {title} | оценка {score}/100 | риск: {risk}")
        if url.startswith(("https://", "http://")):
            lines.append(url[:300])
        lines.append("")
    lines.append("Это только подбор и подготовка. Отклики, принятие заказов и расходы — только после твоего подтверждения.")
    return "\\n".join(lines)[:3900]


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Telegram: секрет TELEGRAM_BOT_TOKEN отсутствует.")
    configured_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    try:
        if configured_chat:
            chat_id = int(configured_chat)
            print("Telegram: использую TELEGRAM_CHAT_ID из GitHub Secrets.")
        else:
            chat_id = find_chat_id(token)
        if not chat_id:
            raise SystemExit("Telegram chat not found. Один раз открой личный чат с ботом, нажми Start или отправь /start, затем повтори запуск.")
        telegram("sendMessage", token, {"chat_id": chat_id, "text": make_report(), "disable_web_page_preview": "true"})
        print("Telegram report sent successfully.")
    except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError, KeyError) as exc:
        raise SystemExit(f"Telegram notification failed: {type(exc).__name__}: {str(exc)[:180]}") from None


if __name__ == "__main__":
    main()
