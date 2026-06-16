"""
Telegram-бот для поиска научных статей о British Shorthair.

Команды:
  /start   — приветствие
  /help    — справка
  /articles [тема] — поиск статей
  /random  — случайная статья
  /top     — топ-3 по убедительности

Запуск: python bot.py
Требуется переменная окружения TELEGRAM_BOT_TOKEN.
"""

import asyncio
import logging
import sys

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes

from config import TELEGRAM_BOT_TOKEN
from database import cleanup_expired, get_random_article, get_recent_articles, get_top_articles
from formatters import format_article, format_articles_list, format_top_articles
from search.aggregator import normalize_topic, search_articles

# --- Логирование ---
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Обработчики команд
# ---------------------------------------------------------------------------

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /start — приветствие и краткая инструкция."""
    text = (
        "🐱 <b>Добро пожаловать в BSH Research Bot!</b>\n\n"
        "Я ищу <b>реальные научные публикации</b> о британской короткошёрстной "
        "(British Shorthair) из авторитетных источников: PubMed, Crossref, "
        "Google Scholar, ResearchGate.\n\n"
        "<b>Важно:</b> я не выдумываю статьи. Если прямых доказательств "
        "«лучшей породы» мало, честно укажу на косвенные данные.\n\n"
        "<b>Команды:</b>\n"
        "/articles [тема] — поиск статей\n"
        "/random — случайная статья\n"
        "/top — топ-3 по доказательной базе\n"
        "/help — полная справка\n\n"
        "<b>Темы:</b> здоровье, характер, интеллект, внешность, уход"
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /help — описание всех команд."""
    text = (
        "📖 <b>Справка по командам</b>\n\n"
        "/start — приветствие и краткая инструкция\n"
        "/help — этот список команд\n\n"
        "/articles [тема] — поиск научных статей.\n"
        "  Темы: <code>здоровье</code>, <code>характер</code>, "
        "<code>интеллект</code>, <code>внешность</code>, <code>уход</code>\n"
        "  Без темы — последние 5 статей из кэша.\n"
        "  Пример: <code>/articles здоровье</code>\n\n"
        "/random — случайная статья из базы (кэш 24 ч)\n"
        "/top — топ-3 статьи по метрике убедительности\n\n"
        "<b>Метрика убедительности (1–10):</b>\n"
        "тип источника, DOI, год, цитируемость, упоминание BSH.\n\n"
        "<b>Научная этика:</b> бот показывает только найденные публикации "
        "и помечает косвенные доказательства."
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def articles_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Команда /articles [тема].
    С темой — поиск; без темы — последние 5 из кэша.
    """
    raw_topic = " ".join(context.args).strip() if context.args else None

    # Без темы — показываем кэш
    if not raw_topic:
        recent = get_recent_articles(5)
        if not recent:
            await update.message.reply_text(
                "📭 Кэш пуст. Укажите тему для поиска:\n"
                "<code>/articles здоровье</code>",
                parse_mode=ParseMode.HTML,
            )
            return
        messages = format_articles_list(recent, "📋 Последние 5 статей из кэша:")
        for msg in messages:
            await _safe_reply(update, msg)
        return

    # Нормализация темы
    topic = normalize_topic(raw_topic)
    if topic is None:
        await update.message.reply_text(
            f"❓ Тема «{raw_topic}» не распознана.\n"
            "Доступные: здоровье, характер, интеллект, внешность, уход",
        )
        return

    # Уведомление о начале поиска (долгая операция)
    status_msg = await update.message.reply_text(
        f"🔍 Ищу статьи по теме «{raw_topic}»…\n"
        "Это может занять 30–60 секунд.",
    )

    try:
        articles, status = await search_articles(topic=raw_topic)
    except Exception as exc:
        logger.exception("articles_command error: %s", exc)
        await status_msg.edit_text(
            f"❌ Произошла ошибка: {exc}\nПопробуйте позже."
        )
        return

    await status_msg.delete()

    if not articles:
        await update.message.reply_text(status)
        return

    # Показываем до 5 лучших по убедительности
    top_articles = articles[:5]
    messages = format_articles_list(top_articles, status)
    for msg in messages:
        await _safe_reply(update, msg)


async def random_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /random — случайная статья."""
    article = get_random_article()
    if not article:
        await update.message.reply_text(
            "📭 База пуста. Сначала выполните поиск:\n"
            "<code>/articles здоровье</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    await _safe_reply(update, format_article(article))


async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /top — топ-3 по доказательной базе."""
    top = get_top_articles(3)
    if not top:
        # Попробуем выполнить общий поиск
        await update.message.reply_text(
            "🔍 Кэш пуст, запускаю поиск…",
        )
        articles, status = await search_articles()
        if articles:
            top = sorted(articles, key=lambda a: a.credibility_score, reverse=True)[:3]
        else:
            await update.message.reply_text(status)
            return

    await _safe_reply(update, format_top_articles(top))


async def _safe_reply(update: Update, text: str) -> None:
    """Отправка с HTML и fallback при ошибке разметки."""
    try:
        await update.message.reply_text(text, parse_mode=ParseMode.HTML, disable_web_page_preview=False)
    except Exception:
        # Убираем HTML при ошибке парсинга
        import re
        plain = re.sub(r"<[^>]+>", "", text)
        await update.message.reply_text(plain[:4000])


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Глобальный обработчик ошибок."""
    logger.error("Exception while handling an update:", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text(
            "⚠️ Произошла внутренняя ошибка. Попробуйте команду ещё раз."
        )


async def periodic_cleanup(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Периодическая очистка устаревшего кэша (каждые 6 часов)."""
    removed = cleanup_expired()
    if removed:
        logger.info("Очищено устаревших записей: %d", removed)


def main() -> None:
    """Точка входа."""
    if not TELEGRAM_BOT_TOKEN:
        print(
            "Ошибка: не задан TELEGRAM_BOT_TOKEN.\n"
            "Создайте бота через @BotFather и выполните:\n"
            "  set TELEGRAM_BOT_TOKEN=ваш_токен   (Windows)\n"
            "  export TELEGRAM_BOT_TOKEN=ваш_токен (Linux/macOS)",
            file=sys.stderr,
        )
        sys.exit(1)

    # Сборка приложения (python-telegram-bot v20.x — полностью async)
    application = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(30)
        .build()
    )

    # Регистрация обработчиков команд
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("articles", articles_command))
    application.add_handler(CommandHandler("random", random_command))
    application.add_handler(CommandHandler("top", top_command))

    application.add_error_handler(error_handler)

    # Планировщик очистки кэша
    if application.job_queue:
        application.job_queue.run_repeating(periodic_cleanup, interval=6 * 3600, first=60)

    logger.info("Бот запущен. Ожидание сообщений…")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
