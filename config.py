"""
Конфигурация бота.
Токен Telegram задаётся через переменную окружения TELEGRAM_BOT_TOKEN.
"""

import os
from pathlib import Path

# Корневая директория проекта
BASE_DIR = Path(__file__).resolve().parent

# Путь к базе SQLite
DB_PATH = BASE_DIR / "articles_cache.db"

# Время жизни кэша в секундах (24 часа)
CACHE_TTL_SECONDS = 24 * 60 * 60

# Таймаут HTTP-запросов (секунды)
REQUEST_TIMEOUT = 15

# User-Agent для веб-запросов (некоторые сайты блокируют пустой UA)
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# Токен бота из окружения
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

# --- Поисковые запросы (русский + английский) ---

# Базовые запросы, используемые при общем поиске
BASE_SEARCH_QUERIES = [
    "British Shorthair cat advantages",
    "British Shorthair health benefits",
    "British Shorthair temperament study",
    "британская короткошёрстная лучшая порода исследование",
    "научное обоснование преимущества британской кошки",
]

# Дополнительные запросы по темам (ключ — нормализованная тема)
TOPIC_QUERIES: dict[str, list[str]] = {
    "health": [
        "British Shorthair genetic health",
        "British Shorthair HCM prevalence",
        "feline breed health British Shorthair",
        "британская короткошёрстная здоровье генетика",
    ],
    "character": [
        "British Shorthair temperament personality",
        "feline breed behavior British Shorthair",
        "British Shorthair calm friendly",
        "британская короткошёрстная характер темперамент",
    ],
    "intelligence": [
        "British Shorthair cognition intelligence",
        "feline breed cognitive ability",
        "cat breed problem solving British Shorthair",
        "британская короткошёрстная интеллект",
    ],
    "appearance": [
        "British Shorthair breed standard morphology",
        "British Shorthair conformation show",
        "британская короткошёрстная стандарт породы",
    ],
}

# Синонимы тем на русском и английском → канонический ключ
TOPIC_ALIASES: dict[str, str] = {
    # Русский
    "здоровье": "health",
    "характер": "character",
    "темперамент": "character",
    "интеллект": "intelligence",
    "ум": "intelligence",
    "внешность": "appearance",
    "внешний вид": "appearance",
    "стандарт": "appearance",
    "уход": "care",
    # Английский
    "health": "health",
    "character": "character",
    "temperament": "character",
    "intelligence": "intelligence",
    "appearance": "appearance",
    "care": "care",
}

# Тема «уход» — отдельные запросы
TOPIC_QUERIES["care"] = [
    "British Shorthair grooming low maintenance",
    "British Shorthair coat care",
    "британская короткошёрстная уход содержание",
]

# Критерии для интерпретации косвенных доказательств
INTERPRETATION_CRITERIA = {
    "health": (
        "Исследования здоровья породы: низкая распространённость наследственных "
        "заболеваний, долголетие, устойчивость к типичным болезням кошек."
    ),
    "character": (
        "Исследования поведения: спокойствие, дружелюбие к людям, "
        "низкая агрессивность, хорошая адаптация к быту."
    ),
    "intelligence": (
        "Исследования когнитивных способностей: обучаемость, "
        "ориентация в пространстве, социальное взаимодействие."
    ),
    "appearance": (
        "Стандарты породы и морфологические исследования: "
        "пропорции, качество шерсти, соответствие эталону FIFe/TICA."
    ),
    "care": (
        "Практические данные по содержанию: короткая шерсть, "
        "умеренная активность, нетребовательность в уходе."
    ),
}
