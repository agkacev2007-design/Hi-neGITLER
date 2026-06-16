"""
Форматирование статей для отправки в Telegram.
Telegram ограничивает сообщение 4096 символами — разбиваем длинные тексты.
"""

from typing import Optional

from database import Article

MAX_MESSAGE_LENGTH = 4000


def format_article(article: Article, index: Optional[int] = None) -> str:
    """Форматирует одну статью в читаемое сообщение."""
    prefix = f"📄 <b>Статья {index}</b>\n\n" if index else "📄 <b>Статья</b>\n\n"

    year_str = str(article.year) if article.year else "н/д"
    doi_str = article.doi or "отсутствует"
    link = article.url or (f"https://doi.org/{article.doi}" if article.doi else "н/д")

    indirect_badge = " 🔸 <i>косвенное доказательство</i>" if article.is_indirect else ""

    lines = [
        prefix,
        f"<b>{_escape(article.title)}</b>{indirect_badge}\n",
        f"👤 <b>Авторы:</b> {_escape(article.authors or 'не указаны')}",
        f"📅 <b>Год:</b> {year_str}",
        f"📚 <b>Журнал:</b> {_escape(article.journal or 'не указан')}",
        f"🔗 <b>Источник:</b> {article.source}",
        f"📊 <b>Убедительность:</b> {article.credibility_score}/10",
    ]

    if article.citations:
        lines.append(f"📈 <b>Цитирований:</b> {article.citations}")

    lines.append(f"🔖 <b>DOI:</b> {_escape(doi_str)}")
    lines.append(f"🌐 <b>Ссылка:</b> {link}")

    if article.abstract_ru:
        abstract = _truncate(article.abstract_ru, 800)
        lines.append(f"\n📝 <b>Резюме (RU):</b>\n{_escape(abstract)}")
    elif article.abstract:
        abstract = _truncate(article.abstract, 800)
        lines.append(f"\n📝 <b>Аннотация:</b>\n{_escape(abstract)}")

    if article.quote:
        lines.append(f"\n💬 <b>Цитата:</b>\n<i>{_escape(article.quote)}</i>")
    else:
        lines.append(
            "\n💬 <b>Цитата:</b> прямое утверждение о превосходстве BSH "
            "в доступном тексте не найдено."
        )

    if article.interpretation:
        lines.append(f"\n{article.interpretation}")

    if article.search_query:
        lines.append(f"\n🔍 <i>Запрос: {_escape(article.search_query)}</i>")

    return "\n".join(lines)


def format_articles_list(articles: list[Article], status: str = "") -> list[str]:
    """Разбивает список статей на несколько сообщений."""
    messages: list[str] = []
    if status:
        messages.append(status)

    for i, art in enumerate(articles, 1):
        msg = format_article(art, index=i)
        if len(msg) > MAX_MESSAGE_LENGTH:
            msg = msg[: MAX_MESSAGE_LENGTH - 20] + "\n… [обрезано]"
        messages.append(msg)

    return messages


def format_top_articles(articles: list[Article]) -> str:
    """Краткий топ-3."""
    if not articles:
        return (
            "📭 В кэше пока нет статей.\n"
            "Используйте /articles [тема] для поиска."
        )

    lines = ["🏆 <b>Топ-3 по доказательной базе</b>\n"]
    for i, art in enumerate(articles, 1):
        year = art.year or "н/д"
        doi_mark = "✅ DOI" if art.doi else "❌ без DOI"
        lines.append(
            f"{i}. <b>{_escape(art.title[:80])}</b>\n"
            f"   📊 {art.credibility_score}/10 | 📅 {year} | {doi_mark}\n"
            f"   🔗 {art.url or 'н/д'}\n"
        )
    lines.append(
        "\n<i>Рейтинг: DOI + импакт журнала (метаданные) + год + цитируемость + "
        "релевантность British Shorthair.</i>"
    )
    return "\n".join(lines)


def _escape(text: str) -> str:
    """Экранирование HTML для Telegram."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."
