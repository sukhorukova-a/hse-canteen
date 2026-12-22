"""Telegram-бот HSE Canteen с кнопками, категориями и фильтрами.

Команды:
    /start - открыть главное меню
    /menu - показать все блюда
    /search текст - найти блюдо по тексту
    /help - показать помощь

Токен хранится в локальном файле .env в корне проекта.
Не вставляйте токен в этот файл и не публикуйте его в GitHub.
"""

import logging
import os

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from menu_service import (
    filter_dishes,
    format_menu,
    get_allergens,
    get_categories,
    load_menu,
    search_dishes,
)

# Ищем .env в корне проекта. При запуске из корня проекта этот вызов его найдёт.
load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Telegram допускает сообщения ограниченной длины. Оставляем запас до лимита API.
TELEGRAM_MESSAGE_LIMIT = 3900


# -----------------------------------------------------------------------------
# КЛАВИАТУРЫ
# -----------------------------------------------------------------------------

def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Кнопки главного меню бота."""
    keyboard = [
        [InlineKeyboardButton("🍽 Всё меню", callback_data="menu:all")],
        [InlineKeyboardButton("📂 Категории", callback_data="menu:categories")],
        [InlineKeyboardButton("💰 Фильтр по цене", callback_data="menu:prices")],
        [InlineKeyboardButton("⚠️ Фильтр по аллергенам", callback_data="menu:allergens")],
        [InlineKeyboardButton("🔎 Как искать блюда", callback_data="menu:search_help")],
    ]
    return InlineKeyboardMarkup(keyboard)


def categories_keyboard() -> InlineKeyboardMarkup:
    """Создать кнопки категорий на основе актуального CSV-файла."""
    keyboard = [
        [InlineKeyboardButton(category, callback_data=f"category:{category}")]
        for category in get_categories()
    ]
    keyboard.append([InlineKeyboardButton("↩️ Главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(keyboard)


def prices_keyboard() -> InlineKeyboardMarkup:
    """Создать кнопки максимальной цены."""
    limits = [100, 150, 200, 250, 300, 500]
    keyboard = [
        [InlineKeyboardButton(f"До {limit} ₽", callback_data=f"price:{limit}")]
        for limit in limits
    ]
    keyboard.append([InlineKeyboardButton("↩️ Главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(keyboard)


def allergens_keyboard(selected: set[str]) -> InlineKeyboardMarkup:
    """Создать переключатели аллергенов и кнопку применения фильтра."""
    keyboard = []

    for allergen in get_allergens():
        is_selected = allergen in selected
        label = f"✅ Исключить: {allergen}" if is_selected else f"Исключить: {allergen}"
        keyboard.append([
            InlineKeyboardButton(
                label,
                callback_data=f"allergen:toggle:{allergen}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton("Показать подходящие блюда", callback_data="allergen:apply")
    ])
    keyboard.append([
        InlineKeyboardButton("Очистить выбор", callback_data="allergen:clear")
    ])
    keyboard.append([
        InlineKeyboardButton("↩️ Главное меню", callback_data="menu:home")
    ])
    return InlineKeyboardMarkup(keyboard)


# -----------------------------------------------------------------------------
# ОТПРАВКА СООБЩЕНИЙ
# -----------------------------------------------------------------------------

async def send_long_message(
    message,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Разбить длинный текст на части и отправить его сообщениями."""
    blocks = text.split("\n\n──────────────\n\n")
    chunks: list[str] = []
    current_chunk = ""

    for block in blocks:
        separator = "\n\n──────────────\n\n" if current_chunk else ""
        candidate = current_chunk + separator + block

        if len(candidate) > TELEGRAM_MESSAGE_LIMIT and current_chunk:
            chunks.append(current_chunk)
            current_chunk = block
        else:
            current_chunk = candidate

    if current_chunk:
        chunks.append(current_chunk)

    for index, chunk in enumerate(chunks):
        # Кнопки прикрепляем к последней части ответа.
        markup = reply_markup if index == len(chunks) - 1 else None
        await message.reply_text(chunk, reply_markup=markup)


async def show_results(query, title: str, dishes: list[dict]) -> None:
    """Показать заголовок результата и карточки найденных блюд."""
    await query.edit_message_text(
        text=title,
        reply_markup=main_menu_keyboard(),
    )
    await send_long_message(query.message, format_menu(dishes))


# -----------------------------------------------------------------------------
# КОМАНДЫ
# -----------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Приветствие и главное меню с кнопками."""
    message = (
        "Привет! Я бот HSE Canteen 🍽\n\n"
        "Помогу посмотреть меню столовой и найти блюда.\n\n"
        "Сейчас используется демонстрационное меню из файла проекта, "
        "а не подтверждённое актуальное меню столовой.\n\n"
        "Выбери действие с помощью кнопок ниже или напиши название блюда.\n\n"
        "Для текстового поиска можно также использовать /search название."
    )
    await update.effective_message.reply_text(
        message,
        reply_markup=main_menu_keyboard(),
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать инструкцию."""
    await start(update, context)


async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать все блюда из общего CSV-файла."""
    try:
        await send_long_message(
            update.effective_message,
            format_menu(load_menu()),
            reply_markup=main_menu_keyboard(),
        )
    except (OSError, ValueError):
        logger.exception("Не удалось загрузить меню")
        await update.effective_message.reply_text(
            "Не получилось загрузить меню. Попробуйте позже."
        )


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Найти блюдо по тексту после команды /search."""
    query = " ".join(context.args).strip()
    if not query:
        await update.effective_message.reply_text(
            "Напишите, что найти. Например: /search сырники"
        )
        return

    await perform_search(update.effective_message, query)


async def perform_search(message, query: str) -> None:
    """Выполнить текстовый поиск по названию, категории и описанию."""
    try:
        results = search_dishes(query)
    except (OSError, ValueError):
        logger.exception("Ошибка при поиске по меню")
        await message.reply_text("Не получилось выполнить поиск. Попробуйте позже.")
        return

    if not results:
        await message.reply_text(
            f"По запросу «{query}» ничего не найдено. Попробуйте другое название.",
            reply_markup=main_menu_keyboard(),
        )
        return

    await send_long_message(
        message,
        f"Нашёл по запросу «{query}»:\n\n{format_menu(results)}",
        reply_markup=main_menu_keyboard(),
    )


async def text_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Искать блюдо, если пользователь отправил обычный текст."""
    query = (update.effective_message.text or "").strip()
    if query:
        await perform_search(update.effective_message, query)


# -----------------------------------------------------------------------------
# ОБРАБОТКА НАЖАТИЙ НА КНОПКИ
# -----------------------------------------------------------------------------

async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработать нажатия кнопок главного меню и фильтров."""
    query = update.callback_query
    await query.answer()
    data = query.data or ""

    try:
        if data == "menu:home":
            await query.edit_message_text(
                "Главное меню HSE Canteen 🍽\nВыбери, что хочешь сделать:",
                reply_markup=main_menu_keyboard(),
            )
            return

        if data == "menu:all":
            await show_results(query, "🍽 Все блюда из текущего меню:", load_menu())
            return

        if data == "menu:categories":
            await query.edit_message_text(
                "📂 Выбери категорию:",
                reply_markup=categories_keyboard(),
            )
            return

        if data == "menu:prices":
            await query.edit_message_text(
                "💰 Выбери максимальную цену. Блюда дороже указанной суммы не попадут в результаты:",
                reply_markup=prices_keyboard(),
            )
            return

        if data == "menu:allergens":
            context.user_data["selected_allergens"] = set()
            await query.edit_message_text(
                "⚠️ Выбери аллергены, которые нужно исключить.\n\n"
                "Можно выбрать несколько вариантов, а затем нажать «Показать подходящие блюда».\n"
                "Фильтр использует только теги, записанные в menu.csv. "
                "Данные об аллергенах демонстрационные и требуют проверки; "
                "бот не гарантирует безопасность блюда.",
                reply_markup=allergens_keyboard(set()),
            )
            return

        if data == "menu:search_help":
            await query.edit_message_text(
                "🔎 Чтобы найти блюдо, просто напиши его название или часть описания.\n\n"
                "Например: сырники, суп, чай или глютен.\n\n"
                "Также можно использовать команду /search сырники.",
                reply_markup=main_menu_keyboard(),
            )
            return

        if data.startswith("category:"):
            category = data.split(":", maxsplit=1)[1]
            results = filter_dishes(category=category)
            await show_results(query, f"📂 Категория: {category}", results)
            return

        if data.startswith("price:"):
            limit_text = data.split(":", maxsplit=1)[1]
            limit = float(limit_text)
            results = filter_dishes(max_price=limit)
            await show_results(query, f"💰 Блюда стоимостью до {limit:g} ₽ включительно:", results)
            return

        if data.startswith("allergen:toggle:"):
            allergen = data.split(":", maxsplit=2)[2]
            selected = set(context.user_data.get("selected_allergens", set()))

            if allergen in selected:
                selected.remove(allergen)
            else:
                selected.add(allergen)

            context.user_data["selected_allergens"] = selected
            await query.edit_message_text(
                "⚠️ Выбери аллергены, которые нужно исключить.\n\n"
                f"Сейчас выбрано: {', '.join(sorted(selected)) if selected else 'ничего'}.\n"
                "Нажми «Показать подходящие блюда», когда закончишь.",
                reply_markup=allergens_keyboard(selected),
            )
            return

        if data == "allergen:clear":
            context.user_data["selected_allergens"] = set()
            await query.edit_message_text(
                "Выбор очищен. Отметь аллергены для исключения:",
                reply_markup=allergens_keyboard(set()),
            )
            return

        if data == "allergen:apply":
            selected = set(context.user_data.get("selected_allergens", set()))
            if not selected:
                await query.edit_message_text(
                    "Сначала выбери хотя бы один аллерген:",
                    reply_markup=allergens_keyboard(selected),
                )
                return

            results = filter_dishes(excluded_allergens=selected)
            selected_text = ", ".join(sorted(selected))
            await show_results(
                query,
                f"⚠️ Блюда без выбранных аллергенов ({selected_text}):",
                results,
            )
            return

        await query.edit_message_text(
            "Не удалось распознать действие. Открой главное меню командой /start.",
            reply_markup=main_menu_keyboard(),
        )

    except (OSError, ValueError, KeyError):
        logger.exception("Ошибка при обработке кнопки: %s", data)
        await query.edit_message_text(
            "Не получилось обработать запрос. Попробуй ещё раз через /start.",
            reply_markup=main_menu_keyboard(),
        )


def main() -> None:
    """Создать Telegram-приложение и запустить получение сообщений."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError(
            "Не задан TELEGRAM_BOT_TOKEN. Создай файл .env в корне проекта "
            "по примеру .env.example."
        )

    application = Application.builder().token(token).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("menu", menu_command))
    application.add_handler(CommandHandler("search", search_command))
    application.add_handler(CallbackQueryHandler(menu_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_search))

    logger.info("Telegram-бот HSE Canteen запущен.")
    application.run_polling()


if __name__ == "__main__":
    main()
