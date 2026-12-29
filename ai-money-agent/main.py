from __future__ import annotations

import csv
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

import feedparser
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
TRACKS = {
    "Тексты": ["текст", "статья", "описание", "карточк", "редакт", "рерайт", "копирайт", "пост", "контент", "сценарий"],
    "Изображения": ["изображ", "фото", "обработ", "удалить фон", "баннер", "обложк", "инфограф", "дизайн", "презентац"],
    "Короткий контент": ["видео", "shorts", "клип", "рилс", "reels", "монтаж", "субтитр", "youtube", "тик ток", "вертикальн"],
}
# Hard exclusions: reject jobs that are deceptive, unsafe, or clearly unrelated.
EXCLUDE_TERMS = [
    "положительный отзыв", "накрутить отзывы", "фейковый отзыв", "купить аккаунт",
    "аренда аккаунта", "ставки", "казино", "криптоарбитраж", "инвестиции с гарантией",
    "перевод денежных средств", "прием платежей", "оформить карту", "обналич",
    "внести залог", "страховой взнос", "оплатить доступ", "оплата за отклик",
    "работа курьером", "водитель", "актёр", "актер", "модель", "массовка",
    "личное присутствие", "выезд на объект", "ремонт квартиры",
]
RISK_TERMS = [
    "оплатить отклик", "оплата за доступ", "внести залог", "страховой взнос",
    "предоплата исполнителя", "купить аккаунт", "перевести для проверки",
    "написать положительный отзыв", "накрутить отзывы", "фейковый отзыв",
    "гарантированный доход", "без опыта доход",
]
GOOD_TERMS = ["понятное тз", "техническое задание", "пример", "референс", "долгосрочно", "постоянно"]
AI_TERMS = ["нейросет", "ии ", "искусственный интеллект", "шаблон", "субтитр", "транскриб", "инфограф", "описание", "рерайт", "монтаж", "обработка"]


@dataclass
class Lead:
    title: str
    url: str
    summary: str
    source: str
    track: str
    score: int
    risk_level: str
    budget_hint: str
    budget_amount: int
    ai_fit: str
    reason: str
    warning: str
    draft: str


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip()


def classify(text: str) -> tuple[str, int]:
    normalized = text.casefold()
    scores = {name: sum(2 for term in terms if term in normalized) for name, terms in TRACKS.items()}
    track = max(scores, key=scores.get)
    return track, scores[track]


def load_sources() -> list[dict[str, str]]:
    custom = [x.strip() for x in os.getenv("FEED_URLS", "").split(",") if x.strip()]
    if custom:
        return [{"name": url, "url": url} for url in custom]
    config = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    return [item for item in config["sources"] if item.get("enabled")]


def assess(title: str, summary: str, track_score: int) -> tuple[int, str, str, str, str, str]:
    text = (title + " " + summary).casefold()
    risk_hits = [term for term in RISK_TERMS if term in text]
    excluded = [term for term in EXCLUDE_TERMS if term in text]
    budget_text = clean(title + " " + summary)
    budget_match = re.search(r"(\d[\d\s]*(?:[.,]\d{1,2})?)\s*(?:₽|руб(?:лей|ля|ль)?|р\.)", budget_text, re.I)
    if not budget_match:
        budget_match = re.search(r"бюджет\s*[:\-]?\s*(\d[\d\s]*(?:[.,]\d{1,2})?)", budget_text, re.I)
    budget_amount = 0
    if budget_match:
        amount_text = re.sub(r"\s+", "", budget_match.group(1)).replace(",", ".")
        try:
            budget_amount = int(float(amount_text))
        except ValueError:
            budget_amount = 0
    budget = f"{budget_amount:,}".replace(",", " ") + " ₽" if budget_amount else "Не указан"
    ai_hits = [term for term in AI_TERMS if term in text]
    ai_fit = "Высокая" if len(ai_hits) >= 2 else ("Средняя" if ai_hits else "Требует ручной оценки")
    score = min(85, track_score * 10 + sum(4 for term in GOOD_TERMS if term in text))
    if budget_amount >= 1000:
        score += 18  # Give >=1,000 ₽ projects priority in ranking.
    elif budget_amount >= 500:
        score += 10
    else:
        score -= 8
    if risk_hits:
        score -= 45
    if excluded:
        score = 0
    score = max(0, min(100, score))
    reasons = ["Совпадает с одним из поддерживаемых направлений"]
    if budget == "Не указан":
        reasons.append("бюджет не указан — уточнить до отклика")
    if ai_fit == "Высокая":
        reasons.append("есть признаки задачи, которую можно существенно ускорить ИИ")
    if excluded:
        reasons.append("отклонено фильтром: " + ", ".join(excluded[:3]))
    warning = ("ОТКЛОНЕНО: обнаружены неподходящие/сомнительные условия (" + ", ".join(excluded[:4]) + ")."
               if excluded else
               ("Высокий риск: " + ", ".join(risk_hits) + ". Не откликаться."
                if risk_hits else
                "Проверить заказчика, ТЗ, сроки, права на материалы и безопасный порядок оплаты."))
    return score, ("Высокий" if risk_hits or excluded else "Низкий"), budget, budget_amount, ai_fit, "; ".join(reasons), warning


def make_draft(title: str, track: str, summary: str) -> str:
    services = {
        "Тексты": "подготовкой или редактурой текста",
        "Изображения": "дизайном или обработкой изображения",
        "Короткий контент": "монтажом короткого видео или субтитрами",
    }
    detail = f" Вижу в описании: {summary[:180]}." if summary else ""
    return (f"Здравствуйте! Готов обсудить задачу «{title}». Могу помочь с {services[track]}. "
            f"{detail} Уточните, пожалуйста, итоговый формат, объём, срок, бюджет и порядок приёмки. "
            "До согласования ТЗ и безопасного порядка оплаты работу не начинаю.")


def collect(sources: list[dict[str, str]], limit: int, min_score: int) -> list[Lead]:
    found: dict[str, Lead] = {}
    stats = {"feeds": 0, "entries": 0, "matched_track": 0, "filtered_score": 0, "accepted": 0}
    for source in sources:
        url = source["url"]
        if not url.startswith(("https://", "http://")):
            continue
        print(f"Проверяю: {source['name']}")
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; AIMoneyAgent/1.0)", "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8"})
        try:
            try:
                with urllib.request.urlopen(request, timeout=25) as response:
                    feed_body = response.read()
                transport = "direct"
            except urllib.error.HTTPError as direct_error:
                if direct_error.code != 403:
                    raise
                # FL.ru may reject GitHub-hosted runner IPs. Retry only the same
                # public FL.ru RSS through no-key XML relays; no account data is sent.
                feed_body = None
                proxy_errors = []
                proxy_urls = [
                    ("cors.dev", "https://proxy.cors.dev/" + url),
                    ("AllOrigins", "https://api.allorigins.win/raw?url=" + urllib.parse.quote(url, safe="")),
                ]
                for proxy_name, proxy_url in proxy_urls:
                    try:
                        proxy_request = urllib.request.Request(
                            proxy_url,
                            headers={"User-Agent": "Mozilla/5.0 (compatible; AIMoneyAgent/1.0)",
                                     "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8"},
                        )
                        with urllib.request.urlopen(proxy_request, timeout=30) as response:
                            candidate = response.read()
                        candidate_feed = feedparser.parse(candidate)
                        if candidate_feed.entries:
                            feed_body = candidate
                            transport = proxy_name + "_after_direct_403"
                            break
                        proxy_errors.append(proxy_name + ": response contained no RSS entries")
                    except (urllib.error.URLError, TimeoutError, OSError) as proxy_error:
                        code = getattr(proxy_error, "code", "")
                        proxy_errors.append(proxy_name + ": " + (f"HTTP {code}" if code else type(proxy_error).__name__))
                if feed_body is None:
                    stats["feeds"] += 1
                    print(f"Не удалось загрузить RSS {source['name']} после прямого HTTP 403: " + "; ".join(proxy_errors))
                    continue
            parsed = feedparser.parse(feed_body)
            if transport != "direct":
                print(f"RSS {source['name']}: получено через резервный прокси после прямого HTTP 403.")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            stats["feeds"] += 1
            print(f"Не удалось загрузить RSS {source['name']}: {type(exc).__name__}: {str(exc)[:160]}")
            continue
        stats["feeds"] += 1
        stats["entries"] += len(parsed.entries)
        print(f"Получено записей из источника: {len(parsed.entries)}")
        if getattr(parsed, "bozo", False):
            print(f"Предупреждение RSS: {getattr(parsed, 'bozo_exception', 'ошибка разбора')}")
        if getattr(parsed, "bozo", False) and not parsed.entries:
            print(f"Не удалось прочитать ленту: {getattr(parsed, 'bozo_exception', 'unknown error')}")
            continue
        name = source.get("name") or getattr(parsed.feed, "title", url)
        for entry in parsed.entries[:limit]:
            title = clean(getattr(entry, "title", "Без названия"))
            summary = clean(getattr(entry, "summary", ""))
            link = clean(getattr(entry, "link", ""))
            if not link.startswith(("https://", "http://")):
                continue
            track, track_score = classify(title + " " + summary)
            if track_score == 0:
                continue
            stats["matched_track"] += 1
            score, risk, budget, budget_amount, ai_fit, reason, warning = assess(title, summary, track_score)
            if budget_amount < 500:
                stats["filtered_score"] += 1
                continue
            if score < min_score or score == 0:
                stats["filtered_score"] += 1
                continue
            stats["accepted"] += 1
            found[link] = Lead(title, link, summary[:600], name, track, score, risk, budget, budget_amount, ai_fit, reason, warning,
                               make_draft(title, track, summary))
    print("Диагностика источников:", json.dumps(stats, ensure_ascii=False))
    return sorted(found.values(), key=lambda x: (x.risk_level == "Низкий", x.budget_amount >= 1000, x.score, x.budget_amount), reverse=True)


def main() -> None:
    load_dotenv(ROOT / ".env")
    sources = load_sources()
    limit = max(1, int(os.getenv("MAX_ENTRIES_PER_FEED", "60")))
    minimum = max(0, int(os.getenv("MIN_MATCH_SCORE", "18")))
    output = ROOT / "leads.csv"
    leads = collect(sources, limit, minimum) if sources else []
    fields = list(Lead.__dataclass_fields__.keys())
    with output.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(asdict(item) for item in leads)
    print(f"Найдено подходящих задач после фильтра: {len(leads)}")
    print(f"Сохранено в: {output}")
    for number, item in enumerate(leads[:15], 1):
        print()
        print(f"{number}. [{item.track}; приоритет {item.score}/100; риск: {item.risk_level}; ИИ: {item.ai_fit}] {item.title}")
        print(f"Бюджет: {item.budget_hint}")
        print(item.url)
        print(item.warning)
        print("Черновик:", item.draft)


if __name__ == "__main__":
    main()
