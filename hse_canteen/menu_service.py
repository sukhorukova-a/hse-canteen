"""
Общие функции для работы с меню столовой.

Этот модуль читает menu.csv и используется Telegram-ботом.
Позже его можно подключить и к админ-панели, чтобы обе части
проекта работали с едиными правилами обработки меню.
"""

import csv
from pathlib import Path
from typing import Any

# menu.csv лежит рядом с этим файлом.
MENU_FILE = Path(__file__).resolve().parent / "menu.csv"


def load_menu() -> list[dict[str, Any]]:
    """Загрузить все блюда из CSV-файла."""
    if not MENU_FILE.exists():
        raise FileNotFoundError(f"Файл меню не найден: {MENU_FILE}")

    # utf-8-sig корректно читает CSV как с BOM, так и без него.
    with MENU_FILE.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        return list(reader)


def is_available(dish: dict[str, Any]) -> bool:
    """Проверить, доступно ли блюдо для заказа/показа как имеющееся."""
    return dish.get("status", "").strip().lower() in {"есть", "мало"}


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
    status = dish.get("status", "неизвестно").strip().lower()
    status_labels = {
        "есть": "В наличии",
        "мало": "Осталось мало",
        "закончилось": "Нет в наличии",
    }

    allergens = dish.get("allergens", "").strip()
    if not allergens or allergens.casefold() == "нет":
        allergens = "не указаны"

    return (
        f"🍽 {dish.get('name', 'Без названия')}\n"
        f"Категория: {dish.get('category', 'не указана')}\n"
        f"Цена: {dish.get('price', '?')} ₽\n"
        f"Статус: {status_labels.get(status, status)}\n"
        f"Аллергены: {allergens}\n"
        f"Описание: {dish.get('description', 'нет описания')}"
    )


def format_menu(dishes: list[dict[str, Any]] | None = None) -> str:
    """Сформировать список блюд. Если список не передан — загрузить меню."""
    if dishes is None:
        dishes = load_menu()

    if not dishes:
        return "Пока ничего не найдено."

    cards = [format_dish(dish) for dish in dishes]
    return "\n\n──────────────\n\n".join(cards)
