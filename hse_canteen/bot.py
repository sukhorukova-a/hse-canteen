"""
Telegram-бот HSE Canteen.

Команды:
    /start — приветствие и инструкция
    /menu — показать меню
    /search текст — найти блюдо
    /help — справка

Токен хранится в переменной окружения TELEGRAM_BOT_TOKEN.
Не вставляйте токен прямо в исходный код и не публикуйте его в GitHub.
"""

import logging
import os

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from menu_service import format_menu, load_menu, search_dishes

# Загружаем настройки из локального файла .env, если он существует.
load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Telegram ограничивает длину одного сообщения. Разобьём длинный ответ
# на несколько частей, чтобы меню из CSV не обрезалось.
TELEGRAM_MESSAGE_LIMIT = 3900


async def send_long_message(update: Update, text: str) -> None:
    """Отправить длинный текст несколькими сообщениями."""
    if update.effective_message is None:
        return

    chunks = []
    current_chunk = ""

    for block in text.split("\n\n──────────────\n\n"):
        candidate = block if not current_chunk else current_chunk + "\n\n──────────────\n\n" + block

        if len(candidate) > TELEGRAM_MESSAGE_LIMIT and current_chunk:
            chunks.append(current_chunk)
            current_chunk = block
        else:
            current_chunk = candidate

    if current_chunk:
        chunks.append(current_chunk)

    for chunk in chunks:
        await update.effective_message.reply_text(chunk)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /start."""
    message = (
        "Привет! Я бот HSE Canteen 🍽\n\n"
        "Я помогу посмотреть меню столовой и найти блюда.\n\n"
        "Доступные команды:\n"
        "/menu — показать меню\n"
        "/search название — найти блюдо\n"
        "/help — помощь\n\n"
        "Также можешь просто написать название блюда или ингредиент."
    )
    await update.effective_message.reply_text(message)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /help."""
    await start(update, context)


async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать меню из общего CSV-файла."""
    try:
        dishes = load_menu()
        await send_long_message(update, format_menu(dishes))
    except (OSError, ValueError) as error:
        logger.exception("Не удалось загрузить меню")
        await update.effective_message.reply_text(
            "Не получилось загрузить меню. Попробуйте позже."
        )


async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Найти блюдо по запросу после команды /search."""
    query = " ".join(context.args).strip()

    if not query:
        await update.effective_message.reply_text(
            "Напишите, что найти. Например: /search сырники"
        )
        return

    await perform_search(update, query)


async def perform_search(update: Update, query: str) -> None:
    """Выполнить поиск и отправить найденные блюда."""
    try:
        results = search_dishes(query)
    except (OSError, ValueError):
        logger.exception("Ошибка при поиске по меню")
        await update.effective_message.reply_text(
            "Не получилось выполнить поиск. Попробуйте позже."
        )
        return

    if not results:
        await update.effective_message.reply_text(
            f"По запросу «{query}» ничего не найдено. Попробуйте другое название."
        )
        return

    await send_long_message(
        update,
        f"Нашёл по запросу «{query}»:\n\n{format_menu(results)}",
    )


async def text_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Искать блюдо, если пользователь отправил обычный текст."""
    query = (update.effective_message.text or "").strip()
    if query:
        await perform_search(update, query)


def main() -> None:
    """Создать приложение Telegram и запустить polling."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError(
            "Не задан TELEGRAM_BOT_TOKEN. Создайте файл .env по примеру .env.example."
        )

    application = Application.builder().token(token).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("menu", menu_command))
    application.add_handler(CommandHandler("search", search_command))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, text_search)
    )

    logger.info("Telegram-бот HSE Canteen запущен.")
    application.run_polling()


if __name__ == "__main__":
    main()
