"""
Агрегатор поиска: объединяет PubMed, Crossref, Google Scholar, ResearchGate.
Дедупликация по DOI/URL, перевод аннотаций, кэширование в SQLite.
"""

import asyncio
import hashlib
import logging
from typing import Optional

from config import BASE_SEARCH_QUERIES, INTERPRETATION_CRITERIA, TOPIC_ALIASES, TOPIC_QUERIES
from database import (
    Article,
    cache_search,
    get_cached_search,
    save_articles,
)
from search.crossref import search_crossref, verify_doi
from search.pubmed import search_pubmed
from search.researchgate import search_researchgate
from search.scholar import search_scholar
from translator import translate_to_russian

logger = logging.getLogger(__name__)


def normalize_topic(raw_topic: Optional[str]) -> Optional[str]:
    """Нормализует тему из пользовательского ввода."""
    if not raw_topic:
        return None
    key = raw_topic.strip().lower()
    return TOPIC_ALIASES.get(key, key if key in TOPIC_QUERIES else None)


def build_queries(topic: Optional[str] = None) -> list[str]:
    """
    Формирует список внутренних поисковых запросов.
    Примеры:
      topic=None  → все базовые запросы
      topic=health → базовые + запросы по здоровью
    """
    queries = list(BASE_SEARCH_QUERIES)
    if topic and topic in TOPIC_QUERIES:
        queries.extend(TOPIC_QUERIES[topic])
    return queries


def _cache_key(topic: Optional[str]) -> str:
    normalized = topic or "all"
    return hashlib.md5(normalized.encode()).hexdigest()


def _deduplicate(articles: list[Article]) -> list[Article]:
    """Убирает дубликаты по DOI или URL."""
    seen: set[str] = set()
    unique: list[Article] = []
    for art in articles:
        key = (art.doi or art.url or art.title).lower().strip()
        if key and key not in seen:
            seen.add(key)
            unique.append(art)
    return unique


def _enrich_with_crossref(articles: list[Article]) -> list[Article]:
    """Кросс-проверка DOI через Crossref — обновляет метаданные."""
    for art in articles:
        if not art.doi:
            continue
        meta = verify_doi(art.doi)
        if not meta:
            continue
        if not art.journal:
            journals = meta.get("container-title", [])
            if journals:
                art.journal = journals[0]
        if not art.citations:
            art.citations = meta.get("is-referenced-by-count", 0) or 0
        if art.abstract in ("", "Аннотация недоступна в Crossref.", "Аннотация недоступна (только сниппет Scholar)."):
            abstract = meta.get("abstract", "")
            if abstract:
                import re
                art.abstract = re.sub(r"<[^>]+>", "", abstract)
    return articles


def _add_interpretation(articles: list[Article], topic: Optional[str]) -> list[Article]:
    """
    Добавляет аргументацию при косвенных доказательствах.
    Научная этика: честно указываем слабость связи.
    """
    criteria_key = topic or "health"
    criteria_text = INTERPRETATION_CRITERIA.get(
        criteria_key,
        INTERPRETATION_CRITERIA.get("health", ""),
    )

    for art in articles:
        if art.is_indirect and not art.interpretation:
            art.interpretation = (
                f"⚠️ Косвенное доказательство.\n"
                f"Критерий: {criteria_text}\n"
                f"Вывод: данные позволяют предположить высокие показатели BSH "
                f"по этому критерию, но прямого сравнения «лучшей породы» "
                f"в литературе обычно нет — это интерпретация, а не установленный факт."
            )
    return articles


def _search_sync(queries: list[str], topic: str, per_source: int = 3) -> list[Article]:
    """Синхронный поиск по всем источникам (для asyncio.to_thread)."""
    all_articles: list[Article] = []

    for query in queries:
        # Приоритет: Scholar → PubMed → Crossref → ResearchGate
        all_articles.extend(search_scholar(query, topic, per_source))
        all_articles.extend(search_pubmed(query, topic, per_source))
        all_articles.extend(search_crossref(query, topic, per_source))
        all_articles.extend(search_researchgate(query, topic, max_results=2))

    all_articles = _deduplicate(all_articles)
    all_articles = _enrich_with_crossref(all_articles)
    all_articles.sort(key=lambda a: a.credibility_score, reverse=True)
    return all_articles


async def _translate_articles(articles: list[Article]) -> list[Article]:
    """Переводит аннотации на русский параллельно."""
    tasks = [translate_to_russian(art.abstract) for art in articles]
    translations = await asyncio.gather(*tasks, return_exceptions=True)
    for art, tr in zip(articles, translations):
        if isinstance(tr, Exception):
            art.abstract_ru = f"[Ошибка перевода] {art.abstract[:500]}"
        else:
            art.abstract_ru = tr
    return articles


async def search_articles(
    topic: Optional[str] = None,
    force_refresh: bool = False,
) -> tuple[list[Article], str]:
    """
    Главная функция поиска.

    Returns:
        (список статей, статусное сообщение)
    """
    normalized = normalize_topic(topic)
    cache_key = _cache_key(normalized)

    if not force_refresh:
        cached = get_cached_search(cache_key)
        if cached is not None:
            return cached, "📦 Результаты из кэша (актуальны 24 ч)."

    queries = build_queries(normalized)
    search_topic = normalized or "general"

    try:
        articles = await asyncio.to_thread(_search_sync, queries, search_topic)
    except Exception as exc:
        logger.exception("Ошибка поиска: %s", exc)
        return [], f"❌ Ошибка при поиске: {exc}"

    if not articles:
        return [], (
            "😔 Научных статей по запросу не найдено.\n"
            "Возможные причины: блокировка Scholar/ResearchGate, "
            "узкая тема или отсутствие публикаций.\n"
            "Попробуйте другую тему: здоровье, характер, интеллект, внешность."
        )

    articles = _add_interpretation(articles, normalized)

    try:
        articles = await _translate_articles(articles)
    except Exception as exc:
        logger.warning("Ошибка перевода: %s", exc)

    ids = save_articles(articles)
    cache_search(cache_key, [i for i in ids if i])

    status = f"✅ Найдено {len(articles)} статей из {len(queries)} запросов."
    if any(a.is_indirect for a in articles):
        status += (
            "\n⚠️ Часть данных — косвенные доказательства; "
            "бот не выдумывает факты и указывает на ограничения."
        )

    return articles, status
