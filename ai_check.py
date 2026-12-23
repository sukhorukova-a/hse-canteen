"""Проверка ИИ-слоя: python hse_canteen/ai_check.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

import cloud_client

print("Включённые провайдеры:", cloud_client.status())
try:
    print("JSON-тест:", cloud_client.generate('Ответь строго JSON: {"ok": true}', json_mode=True))
    print("Текст-тест:", cloud_client.generate("Одно слово: как дела?"))
    print("OK: ИИ работает")
except cloud_client.AIUnavailable as exc:
    print("ИИ недоступен:", exc)