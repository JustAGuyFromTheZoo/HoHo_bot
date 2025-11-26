"""
Конфигурация бота
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Telegram Bot
BOT_TOKEN = os.getenv("BOT_TOKEN")
BOT_USERNAME = os.getenv("BOT_USERNAME", "secret_santa_bot")

# Database
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./secret_santa.db")

# Настройки
MIN_PARTICIPANTS = 3  # Минимальное количество участников для розыгрыша
ROOM_CODE_LENGTH = 8  # Длина кода комнаты
