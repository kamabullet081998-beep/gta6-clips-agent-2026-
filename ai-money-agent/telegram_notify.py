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
    with urllib.request.urlopen(request, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError("Telegram API returned an unsuccessful response")
    return result


def find_chat_id(token: str) -> int | None:
    updates = telegram("getUpdates", token).get("result", [])
    for update in reversed(updates):
        message = update.get("message") or update.get("edited_message") or {}
        chat = message.get("chat") or {}
        text = (message.get("text") or "").strip()
        if chat.get("type") == "private" and text.startswith("/start"):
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
        "",
    ]
    for item in items[:5]:
        title = str(item.get("title") or "Без названия").replace("\n", " ")[:110]
        score = item.get("score", "?")
        risk = item.get("risk", "не определён")
        url = str(item.get("url") or "")
        lines.append(f"• {title} | оценка {score}/100 | риск: {risk}")
        if url.startswith("https://") or url.startswith("http://"):
            lines.append(url[:300])
        lines.append("")
    lines.append("Это только подбор и подготовка. Отклики, принятие заказов и расходы — только после твоего подтверждения.")
    return "\n".join(lines)[:3900]


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("Telegram не подключён: TELEGRAM_BOT_TOKEN отсутствует.")
        return
    try:
        chat_id = find_chat_id(token)
        if not chat_id:
            print("Telegram chat not found. Open the bot and send /start, then run the workflow again.")
            return
        telegram("sendMessage", token, {"chat_id": chat_id, "text": make_report(), "disable_web_page_preview": "true"})
        print("Telegram report sent successfully.")
    except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError, KeyError) as exc:
        print(f"Telegram notification failed: {type(exc).__name__}: {str(exc)[:180]}")


if __name__ == "__main__":
    main()
