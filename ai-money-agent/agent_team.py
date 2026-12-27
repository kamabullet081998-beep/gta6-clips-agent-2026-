from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "leads.csv"
JSON_OUT = ROOT / "agent_results.json"
REPORT_OUT = ROOT / "agent_report.md"

ROLES = [
    ("scout", "Поисковик", "Берёт только найденные сканером проекты FL.ru."),
    ("analyst", "Аналитик", "Сортирует проекты по приоритету и отмечает неизвестный бюджет."),
    ("writer", "Автор откликов", "Использует черновик и формирует список вопросов заказчику."),
    ("quality", "Контролёр качества", "Отсекает рискованные задания и запрещает выдумывать опыт/сроки/цены."),
    ("coordinator", "Координатор", "Собирает единый отчёт для пользователя."),
]

DANGEROUS = (
    "оплатить отклик", "оплата за доступ", "внести залог", "страховой взнос",
    "купить аккаунт", "перевести для проверки", "фейковый отзыв", "накрутить отзывы",
    "гарантированный доход",
)


def read_leads() -> list[dict[str, str]]:
    if not INPUT.exists():
        return []
    with INPUT.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def quality_check(lead: dict[str, str]) -> tuple[str, list[str]]:
    text = " ".join((lead.get("title", ""), lead.get("summary", ""), lead.get("warning", ""))).casefold()
    flags = [term for term in DANGEROUS if term in text]
    if flags or lead.get("risk_level") == "Высокий":
        return "manual_review", flags or ["Высокий риск по результатам первичного фильтра"]
    return "review_before_contact", []


def prepare(lead: dict[str, str]) -> dict[str, object]:
    status, flags = quality_check(lead)
    questions = [
        "Какой точный объём и итоговый формат результата?",
        "Есть ли примеры или референсы, которым нужно соответствовать?",
        "Какой бюджет и срок выполнения?",
        "Как будет проходить приёмка и оплата?",
    ]
    return {
        "title": lead.get("title", ""),
        "url": lead.get("url", ""),
        "track": lead.get("track", ""),
        "score": int(lead.get("score") or 0),
        "budget": lead.get("budget_hint") or "Не указан",
        "ai_fit": lead.get("ai_fit") or "Требует ручной оценки",
        "risk": lead.get("risk_level") or "Не определён",
        "status": status,
        "quality_flags": flags,
        "draft": lead.get("draft", ""),
        "questions_for_client": questions,
        "execution_note": "Не начинать работу до согласования ТЗ, срока, цены и порядка оплаты.",
    }


def main() -> None:
    leads = read_leads()
    results = [prepare(x) for x in leads]
    results.sort(key=lambda x: (x["status"] == "review_before_contact", x["score"]), reverse=True)
    safe = sum(x["status"] == "review_before_contact" for x in results)
    manual = len(results) - safe
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "platform": "FL.ru",
        "mode": "rules_only_no_external_llm",
        "agents": [{"id": a, "name": b, "role": c} for a, b, c in ROLES],
        "total_leads": len(results),
        "ready_for_human_review": safe,
        "manual_review": manual,
        "results": results,
    }
    JSON_OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# AI Money Agent — отчёт команды помощников",
        "",
        f"Сформирован: {payload['generated_at']}",
        "Площадка: FL.ru",
        "",
        "## Роли команды",
    ]
    lines.extend(f"- **{name}** — {role}" for _, name, role in ROLES)
    lines += [
        "",
        "## Итог",
        f"- Найдено проектов: **{len(results)}**",
        f"- Можно проверить вручную: **{safe}**",
        f"- Требуют особой проверки: **{manual}**",
        "",
        "> Важно: сейчас работает бесплатная детерминированная оркестрация без внешней LLM/API. Это не полноценные автономные ИИ-модели. Ни один отклик не отправляется автоматически.",
        "",
    ]
    if not results:
        lines += ["Подходящих проектов не найдено. Это честный нулевой результат, а не ошибка и не повод придумывать заказы.", ""]
    for i, item in enumerate(results[:20], 1):
        lines += [
            f"## {i}. {item['title']}",
            f"- Направление: {item['track']} | Приоритет: {item['score']}/100 | Риск: {item['risk']}",
            f"- Бюджет: {item['budget']} | Пригодность ИИ: {item['ai_fit']}",
            f"- Статус: {item['status']}",
            f"- Ссылка: {item['url']}",
        ]
        if item["quality_flags"]:
            lines.append("- Предупреждения: " + ", ".join(item["quality_flags"]))
        lines += ["", "**Черновик отклика:**", item["draft"] or "Черновик отсутствует.", "", "**Что уточнить:**"]
        lines.extend(f"- {q}" for q in item["questions_for_client"])
        lines += ["", "---", ""]
    REPORT_OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Команда помощников обработала проектов: {len(results)}")
    print(f"Отчёт: {REPORT_OUT}")
    print(f"Данные: {JSON_OUT}")


if __name__ == "__main__":
    main()
