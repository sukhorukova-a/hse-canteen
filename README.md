[README.md](https://github.com/user-attachments/files/36728290/README.md)
# HSE Canteen — Telegram MVP

## Что добавлено

- `hse_canteen/menu_service.py` — общие функции чтения и поиска по `menu.csv`.
- `hse_canteen/bot.py` — Telegram-бот с командами `/start`, `/menu`, `/search`, `/help`.
- `.env.example` — пример файла для хранения токена.
- `requirements.txt` — зависимости проекта.

Бот читает тот же `hse_canteen/menu.csv`, который использует существующая админ-панель.
Поэтому изменения статусов блюд в CSV будут видны боту после следующего запроса.

## Установка

Из корневой папки проекта выполните:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Установите зависимости:

```bash
pip install -r hse_canteen/requirements.txt
```

Создайте файл `.env` в корневой папке проекта и добавьте токен:

```env
TELEGRAM_BOT_TOKEN=ваш_токен
```

## Запуск Telegram-бота

Из корневой папки проекта:

```bash
python hse_canteen/bot.py
```

## Запуск админ-панели

В отдельном терминале:

```bash
streamlit run hse_canteen/app.py
```

## Важно

- Не публикуйте `.env` и токен бота в GitHub.
- Текущие блюда в CSV являются демонстрационными (`is_demo=да`).
- Этот этап реализует только просмотр меню и поиск. ИИ, отзывы и предзаказы будут добавлены отдельно.
- Бот не подтверждает заказы и не обещает наличие блюда: он показывает статус из CSV.
