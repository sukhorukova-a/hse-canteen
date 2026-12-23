"""Telegram-бот HSE Canteen: меню, фильтры и бесплатный ИИ-поиск (Ollama)."""

import asyncio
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
from telegram.request import HTTPXRequest

import ai_service
from ai_service import AIUnavailable
from menu_service import (
    filter_dishes,
    format_menu,
    get_allergens,
    get_categories,
    load_menu,
    search_dishes,
)

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TELEGRAM_MESSAGE_LIMIT = 3900

AI_MARKERS = (
    "?", "без ", "до ", "руб", "не дороже", "дешев", "бюджет",
    "что-нибудь", "что нибудь", "что мне", "что бы", "хочу",
    "посовет", "подбери", "рекоменд", "можно", "есть ли",
    "какой", "какие", "чем",
)


# -----------------------------------------------------------------------------
# УДАЛЕНИЕ ПРЕДЫДУЩИХ СООБЩЕНИЙ БОТА
# -----------------------------------------------------------------------------

async def delete_previous_bot_message(message, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Удаляет предыдущее сообщение бота в этом чате, если оно есть."""
    last_msg_id = context.user_data.get("last_bot_message_id")
    if last_msg_id:
        try:
            await context.bot.delete_message(
                chat_id=message.chat_id,
                message_id=last_msg_id,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Не удалось удалить сообщение #%s: %s", last_msg_id, exc)
        else:
            logger.info("Удалил предыдущее сообщение #%s", last_msg_id)
        context.user_data.pop("last_bot_message_id", None)


def save_bot_message_id(message, context: ContextTypes.DEFAULT_TYPE, sent_message) -> None:
    """Сохраняет ID отправленного сообщения для последующего удаления."""
    if sent_message:
        context.user_data["last_bot_message_id"] = sent_message.message_id
        logger.info("Сохранил ID сообщения #%s для удаления", sent_message.message_id)


# -----------------------------------------------------------------------------
# КЛАВИАТУРЫ
# -----------------------------------------------------------------------------

def main_menu_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton("🍽 Всё меню", callback_data="menu:all")],
        [InlineKeyboardButton("📂 Категории", callback_data="menu:categories")],
        [InlineKeyboardButton("💰 Фильтр по цене", callback_data="menu:prices")],
        [InlineKeyboardButton("⚠️ Фильтр по аллергенам", callback_data="menu:allergens")],
        [InlineKeyboardButton("🤖 Умный поиск (ИИ)", callback_data="menu:ai")],
        [InlineKeyboardButton("🔎 Как искать блюда", callback_data="menu:search_help")],
    ]
    return InlineKeyboardMarkup(keyboard)


def categories_keyboard() -> InlineKeyboardMarkup:
    keyboard = [
        [InlineKeyboardButton(c, callback_data=f"category:{c}")]
        for c in get_categories()
    ]
    keyboard.append([InlineKeyboardButton("↩️ Главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(keyboard)


def prices_keyboard() -> InlineKeyboardMarkup:
    limits = [100, 150, 200, 250, 300, 500]
    keyboard = [
        [InlineKeyboardButton(f"До {limit} ₽", callback_data=f"price:{limit}")]
        for limit in limits
    ]
    keyboard.append([InlineKeyboardButton("↩️ Главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(keyboard)


def allergens_keyboard(selected: set[str]) -> InlineKeyboardMarkup:
    keyboard = []
    for allergen in get_allergens():
        label = f"✅ Исключить: {allergen}" if allergen in selected else f"Исключить: {allergen}"
        keyboard.append([InlineKeyboardButton(label, callback_data=f"allergen:toggle:{allergen}")])
    keyboard.append([InlineKeyboardButton("Показать подходящие блюда", callback_data="allergen:apply")])
    keyboard.append([InlineKeyboardButton("Очистить выбор", callback_data="allergen:clear")])
    keyboard.append([InlineKeyboardButton("↩️ Главное меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(keyboard)


# -----------------------------------------------------------------------------
# ОТПРАВКА СООБЩЕНИЙ
# -----------------------------------------------------------------------------

async def send_long_message(message, text: str, context: ContextTypes.DEFAULT_TYPE, reply_markup: InlineKeyboardMarkup | None = None) -> None:
    """Отправляет длинное сообщение, удалив предыдущее."""
    await delete_previous_bot_message(message, context)

    blocks = text.split("\n\n──────────────\n\n")
    chunks: list[str] = []
    current = ""
    for block in blocks:
        sep = "\n\n──────────────\n\n" if current else ""
        candidate = current + sep + block
        if len(candidate) > TELEGRAM_MESSAGE_LIMIT and current:
            chunks.append(current)
            current = block
        else:
            current = candidate
    if current:
        chunks.append(current)

    last_sent = None
    for index, chunk in enumerate(chunks):
        markup = reply_markup if index == len(chunks) - 1 else None
        last_sent = await message.reply_text(chunk, reply_markup=markup)

    save_bot_message_id(message, context, last_sent)


async def show_results(query, title: str, dishes: list[dict], context: ContextTypes.DEFAULT_TYPE) -> None:
    await query.edit_message_text(text=title, reply_markup=main_menu_keyboard())
    await send_long_message(query.message, format_menu(dishes), context)


# -----------------------------------------------------------------------------
# КОМАНДЫ
# -----------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = (
        "Привет! Я бот HSE Canteen 🍽\n\n"
        "Помогу посмотреть меню столовой и найти блюда.\n\n"
        "Сейчас используется демонстрационное меню из файла проекта.\n\n"
        "Выбери действие кнопками, напиши название блюда или задай вопрос "
        "через /ask (например: /ask что-нибудь без глютена до 200 рублей)."
    )
    await update.effective_message.reply_text(message, reply_markup=main_menu_keyboard())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await start(update, context)


async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        await send_long_message(
            update.effective_message, format_menu(load_menu()), context,
            reply_markup=main_menu_keyboard(),
        )
    except (OSError, ValueError):
        logger.exception("Не удалось загрузить меню")
        await update.effective_message.reply_text("Не получилось загрузить меню. Попробуйте позже.")


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = " ".join(context.args).strip()
    if not query:
        await update.effective_message.reply_text("Напишите, что найти. Например: /search сырники")
        return
    await perform_search(update.effective_message, query, context)


async def ask_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = " ".join(context.args).strip()
    if not query:
        await update.effective_message.reply_text(
            "Напишите вопрос, например: /ask сырники без глютена до 200 рублей"
        )
        return
    await ai_search(update.effective_message, query, context)


async def perform_search(message, query: str, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        results = search_dishes(query)
    except (OSError, ValueError):
        logger.exception("Ошибка при поиске по меню")
        await message.reply_text("Не получилось выполнить поиск. Попробуйте позже.")
        return
    if not results:
        await message.reply_text(
            f"По запросу «{query}» ничего не найдено. Попробуй /ask — умный поиск.",
            reply_markup=main_menu_keyboard(),
        )
        return
    await send_long_message(
        message, f"Нашёл по запросу «{query}»:\n\n{format_menu(results)}", context,
        reply_markup=main_menu_keyboard(),
    )


async def ai_search(message, query: str, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Умный поиск: ИИ превращает запрос в фильтры, а мы честно ищем по CSV."""
    await message.reply_chat_action("typing")
    try:
        parsed = await asyncio.to_thread(ai_service.parse_query, query)
        result = await asyncio.to_thread(ai_service.resolve, parsed)
        dishes, note = result["dishes"], result["note"]

        if dishes:
            header = f"🤖 {note}" if note else f"🤖 По запросу «{query}»:"
            await send_long_message(
                message,
                f"{header}\n\n{format_menu(dishes)}",
                context,
                reply_markup=main_menu_keyboard(),
            )
            return

        answer = await asyncio.to_thread(ai_service.answer_question, query)
        await send_long_message(message, f"🤖 {answer}", context, reply_markup=main_menu_keyboard())

    except AIUnavailable as exc:
        logger.warning("ИИ недоступен: %s, деградируем на обычный поиск", exc)
        await perform_search(message, query, context)
    except Exception as exc:
        logger.exception("Ошибка ИИ-поиска: %s", exc)
        await message.reply_text(
            "ИИ сейчас недоступен. Попробуй /search или кнопки фильтров.",
            reply_markup=main_menu_keyboard(),
        )


async def text_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Короткое название блюда - быстрый поиск. Фраза или пустой результат - ИИ."""
    text = (update.effective_message.text or "").strip()
    if not text:
        return

    low = text.lower()
    looks_like_question = any(m in low for m in AI_MARKERS) or len(text.split()) > 3

    if looks_like_question:
        await ai_search(update.effective_message, text, context)
        return

    try:
        results = search_dishes(text)
    except (OSError, ValueError):
        logger.exception("Ошибка при поиске по меню")
        results = []

    if results:
        await send_long_message(
            update.effective_message,
            f"Нашёл по запросу «{text}»:\n\n{format_menu(results)}",
            context,
            reply_markup=main_menu_keyboard(),
        )
        return

    await ai_search(update.effective_message, text, context)


# -----------------------------------------------------------------------------
# КНОПКИ
# -----------------------------------------------------------------------------

async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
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
            await show_results(query, "🍽 Все блюда из текущего меню:", load_menu(), context)
            return

        if data == "menu:categories":
            await query.edit_message_text("📂 Выбери категорию:", reply_markup=categories_keyboard())
            return

        if data == "menu:prices":
            await query.edit_message_text(
                "💰 Выбери максимальную цену:", reply_markup=prices_keyboard()
            )
            return

        if data == "menu:allergens":
            context.user_data["selected_allergens"] = set()
            await query.edit_message_text(
                "⚠️ Выбери аллергены, которые нужно исключить.\n"
                "Данные об аллергенах демонстрационные; бот не гарантирует безопасность блюда.",
                reply_markup=allergens_keyboard(set()),
            )
            return

        if data == "menu:ai":
            await query.edit_message_text(
                "🤖 Умный поиск на естественном языке.\n\n"
                "Напиши мне вопрос или просьбу, например:\n"
                "• «что-нибудь без глютена до 200 рублей»\n"
                "• «посоветуй сытный завтрак»\n\n"
                "Или используй команду /ask. Обычные названия блюд и так "
                "ищутся мгновенно без ИИ.",
                reply_markup=main_menu_keyboard(),
            )
            return

        if data == "menu:search_help":
            await query.edit_message_text(
                "🔎 Просто напиши название блюда — я найду его мгновенно.\n"
                "Для умного поиска на естественном языке используй /ask "
                "или напиши вопрос со знаком «?».",
                reply_markup=main_menu_keyboard(),
            )
            return

        if data.startswith("category:"):
            category = data.split(":", maxsplit=1)[1]
            await show_results(query, f"📂 Категория: {category}", filter_dishes(category=category), context)
            return

        if data.startswith("price:"):
            limit = float(data.split(":", maxsplit=1)[1])
            await show_results(query, f"💰 Блюда до {limit:g} ₽:", filter_dishes(max_price=limit), context)
            return

        if data.startswith("allergen:toggle:"):
            allergen = data.split(":", maxsplit=2)[2]
            selected = set(context.user_data.get("selected_allergens", set()))
            selected ^= {allergen}
            context.user_data["selected_allergens"] = selected
            chosen = ", ".join(sorted(selected)) if selected else "ничего"
            await query.edit_message_text(
                f"⚠️ Сейчас выбрано для исключения: {chosen}.\n"
                "Нажми «Показать подходящие блюда», когда закончишь.",
                reply_markup=allergens_keyboard(selected),
            )
            return

        if data == "allergen:clear":
            context.user_data["selected_allergens"] = set()
            await query.edit_message_text(
                "Выбор очищен. Отметь аллергены:", reply_markup=allergens_keyboard(set())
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
            await show_results(
                query, f"⚠️ Блюда без ({', '.join(sorted(selected))}):", results, context
            )
            return

        await query.edit_message_text(
            "Не удалось распознать действие. Открой /start.", reply_markup=main_menu_keyboard()
        )

    except (OSError, ValueError, KeyError):
        logger.exception("Ошибка при обработке кнопки: %s", data)
        await query.edit_message_text(
            "Не получилось обработать запрос. Попробуй /start.", reply_markup=main_menu_keyboard()
        )


# -----------------------------------------------------------------------------
# ЗАПУСК
# -----------------------------------------------------------------------------

async def _post_init(app: Application) -> None:
    me = await app.bot.get_me()
    logger.info("✅ Подключён к Telegram: @%s (id=%s)", me.username, me.id)


async def _on_error(update, context) -> None:
    logger.warning("Сбой (бот продолжит работу): %s", type(context.error).__name__)


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Не задан TELEGRAM_BOT_TOKEN в .env")

    logging.getLogger("telegram.ext").setLevel(logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    common = {"connect_timeout": 10.0, "read_timeout": 25.0,
              "write_timeout": 25.0, "pool_timeout": 5.0}
    request = HTTPXRequest(connection_pool_size=8, **common)
    get_updates = HTTPXRequest(**{**common, "read_timeout": 35.0})

    builder = (
        Application.builder()
        .token(token)
        .request(request)
        .get_updates_request(get_updates)
        .post_init(_post_init)
    )
    proxy = os.getenv("TG_PROXY")
    if proxy:
        builder = builder.proxy(proxy).get_updates_proxy(proxy)

    application = builder.build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("menu", menu_command))
    application.add_handler(CommandHandler("search", search_command))
    application.add_handler(CommandHandler("ask", ask_command))
    application.add_handler(CallbackQueryHandler(menu_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_search))
    application.add_error_handler(_on_error)

    logger.info("Запускаю polling (буду переподключаться сам)...")
    application.run_polling(timeout=10, bootstrap_retries=-1)


if __name__ == "__main__":
    main()
