"""
Общие функции для работы с меню столовой.

Этот модуль читает menu.csv. Его используют Telegram-бот и, в дальнейшем,
административная панель. Благодаря этому обе части проекта работают
с одним и тем же источником данных.
"""

import csv
from pathlib import Path
from typing import Any

# menu.csv находится в той же папке, что и menu_service.py.
MENU_FILE = Path(__file__).resolve().parent / "menu.csv"


def load_menu() -> list[dict[str, Any]]:
    """Загрузить все блюда из CSV-файла."""
    if not MENU_FILE.exists():
        raise FileNotFoundError(f"Файл меню не найден: {MENU_FILE}")

    # utf-8-sig корректно читает CSV-файлы с BOM и без него.
    with MENU_FILE.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        return list(reader)


def parse_price(dish: dict[str, Any]) -> float | None:
    """Получить цену блюда числом. Вернуть None, если цена не заполнена."""
    raw_price = str(dish.get("price", "")).strip().replace(",", ".")
    if not raw_price:
        return None

    try:
        return float(raw_price)
    except ValueError:
        return None


def parse_allergens(dish: dict[str, Any]) -> set[str]:
    """Преобразовать строку аллергенов из CSV в множество тегов."""
    raw_allergens = str(dish.get("allergens", "")).strip().casefold()

    if not raw_allergens or raw_allergens in {"нет", "none", "null"}:
        return set()

    # В CSV аллергены разделяются запятыми. Точка с запятой тоже поддерживается.
    raw_allergens = raw_allergens.replace(";", ",")
    return {
        allergen.strip()
        for allergen in raw_allergens.split(",")
        if allergen.strip() and allergen.strip() != "нет"
    }


def get_categories() -> list[str]:
    """Вернуть список уникальных категорий, отсортированный по алфавиту."""
    categories = {
        str(dish.get("category", "")).strip()
        for dish in load_menu()
        if str(dish.get("category", "")).strip()
    }
    return sorted(categories, key=str.casefold)


def get_allergens() -> list[str]:
    """Вернуть список всех аллергенных тегов, встречающихся в меню."""
    allergens: set[str] = set()
    for dish in load_menu():
        allergens.update(parse_allergens(dish))
    return sorted(allergens, key=str.casefold)


def is_available(dish: dict[str, Any]) -> bool:
    """Проверить, можно ли считать блюдо доступным по статусу из CSV."""
    status = str(dish.get("status", "")).strip().casefold()
    return status in {"есть", "мало"}


def filter_dishes(
    dishes: list[dict[str, Any]] | None = None,
    category: str | None = None,
    max_price: float | None = None,
    excluded_allergens: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Отфильтровать блюда по категории, максимальной цене и аллергенам.

    max_price включительный: при значении 300 блюдо за 300 ₽ остаётся в
    результатах, а блюдо за 320 ₽ исключается.
    """
    if dishes is None:
        dishes = load_menu()

    excluded = {item.casefold().strip() for item in (excluded_allergens or set())}
    results = []

    for dish in dishes:
        dish_category = str(dish.get("category", "")).strip()
        if category and dish_category.casefold() != category.casefold():
            continue

        if max_price is not None:
            price = parse_price(dish)
            if price is None or price > max_price:
                continue

        if excluded and parse_allergens(dish).intersection(excluded):
            continue

        results.append(dish)

    return results


def search_dishes(query: str) -> list[dict[str, Any]]:
    """Найти блюда по названию, категории, описанию или аллергенам."""
    normalized_query = query.casefold().strip()
    if not normalized_query:
        return []

    results = []
    for dish in load_menu():
        searchable_text = " ".join(
            str(dish.get(field, ""))
            for field in ("name", "category", "description", "allergens")
        ).casefold()

        if normalized_query in searchable_text:
            results.append(dish)

    return results


def format_dish(dish: dict[str, Any]) -> str:
    """Подготовить понятную карточку одного блюда для Telegram."""
    status = str(dish.get("status", "неизвестно")).strip().casefold()
    status_labels = {
        "есть": "В наличии",
        "мало": "Осталось мало",
        "закончилось": "Нет в наличии",
    }

    allergens = ", ".join(sorted(parse_allergens(dish), key=str.casefold))
    if not allergens:
        allergens = "не указаны в меню"

    return (
        f"🍽 {dish.get('name', 'Без названия')}\n"
        f"Категория: {dish.get('category', 'не указана')}\n"
        f"Цена: {dish.get('price', '?')} ₽\n"
        f"Статус: {status_labels.get(status, status or 'неизвестно')}\n"
        f"Аллергены: {allergens}\n"
        f"Описание: {dish.get('description', 'нет описания')}"
    )


def format_menu(dishes: list[dict[str, Any]] | None = None) -> str:
    """Сформировать список карточек блюд для отправки в Telegram."""
    if dishes is None:
        dishes = load_menu()

    if not dishes:
        return "По выбранным условиям блюда не найдены."

    cards = [format_dish(dish) for dish in dishes]
    return "\n\n──────────────\n\n".join(cards)
