"""AI-слой бота столовой.

Модель не придумывает цены и наличие: она либо переводит свободный запрос
в фильтры (которые мы применяем к CSV), либо отвечает строго по тексту меню.
"""

import json
import logging
import os
import re
import difflib

import cloud_client
from cloud_client import AIUnavailable  # noqa: F401 - реэкспорт для bot.py
from menu_service import (
    filter_dishes,
    format_menu,
    get_allergens,
    get_categories,
    load_menu,
    search_dishes,
)

logger = logging.getLogger(__name__)

PROMPTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts")


def _load_prompt(filename: str, fallback: str) -> str:
    path = os.path.join(PROMPTS_DIR, filename)
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read().strip()
        if text:
            return text
    except OSError:
        pass
    return fallback


def _render(template: str, **values) -> str:
    """Подставляет {placeholder}, НЕ трогая фигурные скобки JSON в промпте."""
    for key, value in values.items():
        template = template.replace("{" + key + "}", str(value))
    return template


PARSE_PROMPT_FALLBACK = """Ты — парсер запросов бота столовой ВШЭ.
Доступные категории: {categories}
Доступные аллергены (теги в меню): {allergens}
Диапазон цен в меню: {min_price}-{max_price} рублей.

Правила:
1. category заполняй ТОЛЬКО если пользователь просит тип блюда ("супы", "завтрак", "десерты", "напитки").
   Если он назвал КОНКРЕТНОЕ блюдо ("сырники", "борщ", "чай") — category ОБЯЗАТЕЛЬНО null.
2. category бери дословно из списка доступных категорий. Не выдумывай новых.
3. keyword — название конкретного блюда, если оно названо; иначе null.
4. exclude_allergens — только теги из списка доступных аллергенов, дословно.
5. max_price — число, если назван бюджет ("до 200", "не дороже 300"); иначе null.

Верни СТРОГО один JSON без пояснений и без markdown:
{"category": <категория или null>,
 "max_price": <число или null>,
 "exclude_allergens": [<аллергены>],
 "keyword": <слово или null>}

Если запрос не про меню — верни
{"category": null, "max_price": null, "exclude_allergens": [], "keyword": null}

Запрос пользователя: {query}"""


def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```[a-zA-Z]*\n", "", text)
    text = re.sub(r"\n```$", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def parse_query(query: str) -> dict:
    dishes = load_menu()
    prices = [float(d.get("price", 0) or 0) for d in dishes] or [0, 1000]
    template = _load_prompt("query_parser.txt", PARSE_PROMPT_FALLBACK)
    prompt = _render(
        template,
        query=query,
        categories=", ".join(get_categories()),
        allergens=", ".join(get_allergens()),
        min_price=min(prices),
        max_price=max(prices),
    )
    try:
        return _extract_json(cloud_client.generate(prompt, json_mode=True))
    except (json.JSONDecodeError, ValueError, KeyError):
        logger.exception("Модель вернула не JSON, считаем запрос непонятным")
        return {"category": None, "max_price": None, "exclude_allergens": [], "keyword": None}


def _narrow(dishes: list[dict], keyword: str) -> list[dict]:
    """Сужает список по названию/описанию, с поправкой на русскую морфологию."""
    low = keyword.lower()
    hit = [
        d for d in dishes
        if low in str(d.get("name", "")).lower()
        or low in str(d.get("description", "")).lower()
    ]
    if hit:
        return hit
    if len(low) > 5:  # "сырники" -> "сырни", чтобы поймать "сырник"
        stem = low[:5]
        hit = [d for d in dishes if stem in str(d.get("name", "")).lower()]
    return hit


def resolve(parsed: dict) -> dict:
    """Ищет блюда и объясняет, что пришлось ослабить. Аллергены не ослабляются никогда."""
    p = normalize_parsed(parsed)
    keyword, category = p["keyword"], p["category"]
    price, excluded = p["max_price"], p["exclude_allergens"]

    def run(cat=None, budget=None):
        return filter_dishes(category=cat, max_price=budget, excluded_allergens=excluded)

    def narrow(dishes):
        return _narrow(dishes, keyword) if keyword else dishes

    dishes = narrow(run(category, price))
    if dishes:
        return {"dishes": dishes, "note": ""}

    notes: list[str] = []

    # объясняем, почему конкретное блюдо не подошло
    if keyword:
        in_menu = _narrow(load_menu(), keyword)
        if not in_menu:
            notes.append(f"«{keyword}» в меню нет.")
        else:
            safe_ids = _ids(filter_dishes(excluded_allergens=excluded))
            blocked = [d for d in in_menu if d.get("dish_id") not in safe_ids]
            if blocked:
                names = ", ".join(str(d.get("name")) for d in blocked)
                notes.append(
                    f"{names} есть в меню, но содержит исключаемые аллергены "
                    f"({', '.join(sorted(excluded))}) — под твой фильтр не подходит."
                )
            elif price is not None:
                pricey = [d for d in in_menu if float(d.get("price", 0) or 0) > price]
                if pricey:
                    names = ", ".join(str(d.get("name")) for d in pricey)
                    notes.append(f"{names} дороже {price:g} ₽.")

    # ослабление: категория -> название -> бюджет
    if category:
        dishes = narrow(run(None, price))
        if dishes:
            return {"dishes": dishes, "note": " ".join(notes)}

    dishes = run(None, price)
    if dishes:
        if keyword:
            notes.append("Показываю другие блюда под твои ограничения.")
        return {"dishes": dishes, "note": " ".join(notes)}

    dishes = run(None, None)
    if dishes and price is not None:
        notes.append(f"В бюджете {price:g} ₽ ничего нет, показываю без ограничения по цене.")
    return {"dishes": dishes, "note": " ".join(notes)}


def apply_filters(parsed: dict) -> list[dict]:
    """Обратная совместимость: только список блюд."""
    return resolve(parsed)["dishes"]

    def run(cat=None, price=None):
        return filter_dishes(category=cat, max_price=price, excluded_allergens=allergens)

    def with_keyword(dishes):
        return _narrow(dishes, keyword) if keyword else dishes

    # 1) самый строгий вариант: всё, что распознала модель
    dishes = with_keyword(run(category, max_price))
    if dishes:
        return dishes

    # 2) категория - самое "угадываемое" поле, снимаем её первой
    if category:
        dishes = with_keyword(run(None, max_price))
        if dishes:
            logger.info("Категория %s не подтвердилась, снял её", category)
            return dishes

    # 3) снимаем название, оставляем бюджет и аллергены
    dishes = run(None, max_price)
    if dishes:
        return dishes

    # 4) последнее ослабление - бюджет. Аллергены сохраняем ВСЕГДА
    return run(None, None)

    if keyword:
        low = keyword.lower()
        narrowed = [
            d for d in dishes
            if low in str(d.get("name", "")).lower()
            or low in str(d.get("description", "")).lower()
        ]
        if narrowed:
            dishes = narrowed
    return dishes


def answer_question(question: str) -> str:
    prompt = (
        "Ты — помощник столовой ВШЭ. Отвечай только по меню ниже, не выдумывай "
        "цены, состав и наличие блюд. Если блюда нет — честно скажи. "
        "Коротко, на русском, без markdown.\n\n"
        f"Меню:\n{format_menu(load_menu())}\n\nВопрос: {question}"
    )
    return cloud_client.generate(prompt).strip()


SUMMARY_PROMPT = """Проанализируй отзывы студентов о столовой ниже.
1) Удали любые персональные данные (имена, ники, телефоны, группы).
2) Верни СТРОГО один JSON без markdown:
{"positive_themes": [<до 5 позитивных тем>],
 "negative_themes": [<до 5 негативных тем>],
 "summary": "<2-3 предложения на русском>"}

Отзывы:
{reviews}"""


def summarize_reviews(raw_reviews: str) -> dict:
    prompt = _render(SUMMARY_PROMPT, reviews=raw_reviews)
    data = _extract_json(cloud_client.generate(prompt, json_mode=True))
    return {
        "positive_themes": list(data.get("positive_themes") or []),
        "negative_themes": list(data.get("negative_themes") or []),
        "summary": data.get("summary") or "",
    }

def _ids(dishes: list[dict]) -> set:
    return {d.get("dish_id") for d in dishes}


def normalize_parsed(parsed: dict) -> dict:
    """Модель предлагает - код проверяет. Приводим разбор к реальности меню."""
    categories = set(get_categories())
    allergens = set(get_allergens())

    keyword = str(parsed.get("keyword") or "").strip()

    category = parsed.get("category")
    # Нечёткое сравнение: модель может вернуть "супы", "завтраки", "супчик" и т.п.
    if category:
        category_lower = category.lower().strip()
        matched = None
        best_ratio = 0.0
        for cat in categories:
            ratio = difflib.SequenceMatcher(None, category_lower, cat.lower()).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                matched = cat
        # Порог 0.6: "супы" vs "суп" = 0.8, "завтраки" vs "завтрак" = 0.9
        if best_ratio >= 0.6:
            category = matched
            logger.info("Нормализовал категорию '%s' -> '%s' (сходство %.2f)", category_lower, matched, best_ratio)
        else:
            logger.warning("Модель вернула неизвестную категорию '%s' (лучшее сходство %.2f), отбрасываю. Доступные: %s", category, best_ratio, categories)
            category = None
    # Если названо конкретное блюдо - категория только мешает
    if keyword:
        category = None

    price = parsed.get("max_price")
    try:
        price = float(price) if price is not None else None
    except (TypeError, ValueError):
        price = None
    if price is not None and price <= 0:
        price = None

    excluded = {a for a in (parsed.get("exclude_allergens") or []) if a in allergens}

    return {
        "keyword": keyword,
        "category": category,
        "max_price": price,
        "exclude_allergens": excluded,
    }