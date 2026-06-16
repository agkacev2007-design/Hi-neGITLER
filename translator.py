"""
Перевод аннотаций на русский язык.
Использует deep-translator (Google Translate, бесплатно).
При ошибке возвращает оригинальный текст с пометкой.
"""

import asyncio
import logging

logger = logging.getLogger(__name__)


def _translate_sync(text: str, max_chars: int = 3000) -> str:
    """Синхронный перевод (вызывается из asyncio.to_thread)."""
    if not text or not text.strip():
        return ""

    # Ограничиваем длину для API перевода
    truncated = text[:max_chars]
    if len(text) > max_chars:
        truncated += "..."

    try:
        from deep_translator import GoogleTranslator

        translator = GoogleTranslator(source="auto", target="ru")
        result = translator.translate(truncated)
        return result or truncated
    except Exception as exc:
        logger.warning("Ошибка перевода: %s", exc)
        return f"[Перевод недоступен] {truncated}"


async def translate_to_russian(text: str) -> str:
    """Асинхронная обёртка для перевода."""
    return await asyncio.to_thread(_translate_sync, text)
