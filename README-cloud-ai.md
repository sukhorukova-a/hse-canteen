# HSE Canteen — облачный AI-модуль

## Что добавлено

- `hse_canteen/cloud_client.py` — универсальный клиент OpenAI-совместимого Chat Completions API.
- `hse_canteen/ai_service.py` — проверка и нормализация JSON-фильтров модели.
- `hse_canteen/prompts/query_parser.txt` — промпт разбора запроса.
- `tests/test_cloud_client.py` — тесты API-клиента с имитацией HTTP-ответов; реальные ключи и сеть не нужны.
- `hse_canteen/bot.py` — свободный текстовый запрос передаётся в ИИ, когда переменные AI_* настроены. Без них сохраняется обычный поиск.

## Конфигурация

Добавьте в локальный `.env` (не загружайте его в GitHub):

```env
AI_API_BASE_URL=
AI_API_KEY=
AI_MODEL=
AI_API_TIMEOUT=30
```

Заполните первые три значения только параметрами сервиса, который разрешён для учебного проекта и предоставлен его ответственным администратором. Поддерживается OpenAI-совместимый endpoint `/chat/completions` с JSON Object Mode.

`AI_API_BASE_URL` — базовый адрес API, заканчивающийся на `/v1` (или эквивалентный префикс провайдера). Клиент добавляет `/chat/completions` самостоятельно.
`AI_API_KEY` — секретный ключ; не вставлять в исходный код, не отправлять в чаты и не публиковать.
`AI_MODEL` — точный идентификатор модели, выданный провайдером.

## Установка и тесты

Из корня репозитория активируйте `.venv`, затем:

```powershell
python -m pip install -r hse_canteen/requirements.txt
python -m unittest discover -s tests -v
python -m py_compile hse_canteen/bot.py hse_canteen/cloud_client.py hse_canteen/ai_service.py
```

## Запуск

```powershell
python hse_canteen/bot.py
```

Если AI_* настройки пустые, бот продолжает работать с обычным поиском. Когда настройки заполнены, свободный текст отправляется в облачную модель, её JSON проверяется в `ai_service.py`, после чего блюда отбирает Python по `menu.csv`.

## Надёжность и безопасность

- Модель только распознаёт фильтры. Она не придумывает блюда и цены.
- Категории и аллергены валидируются по текущему CSV.
- Ошибочный JSON или неизвестные значения не передаются в фильтр.
- API key хранится в локальном `.env` или в secret manager хостинга.
- Этот клиент предназначен для API с OpenAI-совместимым Chat Completions и JSON Object Mode. Проверьте условия, доступность и стоимость API до настройки.
