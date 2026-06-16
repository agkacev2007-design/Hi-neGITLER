"""
Поиск и верификация статей через Crossref API (бесплатный, без ключа).
Используется для кросс-проверки DOI и поиска по метаданным.
"""

import logging
from typing import Optional

import requests

from config import REQUEST_TIMEOUT, USER_AGENT
from database import Article
from scoring import (
    calculate_credibility,
    extract_quote,
    is_direct_breed_mention,
    is_indirect_relevance,
)

logger = logging.getLogger(__name__)

CROSSREF_WORKS_URL = "https://api.crossref.org/works"


def search_crossref(query: str, topic: str = "general", max_results: int = 5) -> list[Article]:
    """Поиск работ в Crossref по запросу."""
    articles: list[Article] = []
    try:
        params = {
            "query": query,
            "rows": max_results,
            "sort": "relevance",
            "mailto": "bsh-cat-bot@example.com",  # polite pool Crossref
        }
        resp = requests.get(
            CROSSREF_WORKS_URL,
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        items = resp.json().get("message", {}).get("items", [])
        articles = [_parse_crossref_item(item, topic, query) for item in items]
        articles = [a for a in articles if a is not None]

    except requests.Timeout:
        logger.error("Crossref: таймаут для '%s'", query)
    except requests.RequestException as exc:
        logger.error("Crossref: ошибка '%s': %s", query, exc)
    except (KeyError, ValueError) as exc:
        logger.error("Crossref: ошибка разбора '%s': %s", query, exc)

    return articles


def verify_doi(doi: str) -> Optional[dict]:
    """Кросс-проверка DOI через Crossref. Возвращает метаданные или None."""
    try:
        url = f"https://api.crossref.org/works/{doi}"
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=REQUEST_TIMEOUT,
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json().get("message")
    except requests.RequestException as exc:
        logger.warning("Crossref verify DOI %s: %s", doi, exc)
        return None


def _parse_crossref_item(item: dict, topic: str, query: str) -> Optional[Article]:
    try:
        title_list = item.get("title", [])
        title = title_list[0] if title_list else "Без названия"

        # Авторы
        authors_list = []
        for author in item.get("author", [])[:5]:
            given = author.get("given", "")
            family = author.get("family", "")
            if family:
                authors_list.append(f"{given} {family}".strip())
        authors = ", ".join(authors_list)
        if len(item.get("author", [])) > 5:
            authors += " et al."

        # Год
        year = None
        for date_field in ("published-print", "published-online", "created"):
            date_parts = item.get(date_field, {}).get("date-parts", [[]])
            if date_parts and date_parts[0]:
                year = date_parts[0][0]
                break

        doi = item.get("DOI")
        url = item.get("URL") or (f"https://doi.org/{doi}" if doi else "")

        # Аннотация (не всегда есть в Crossref)
        abstract = item.get("abstract", "") or ""
        # Crossref иногда отдаёт JATS XML в abstract
        if abstract.startswith("<"):
            import re
            abstract = re.sub(r"<[^>]+>", "", abstract)

        journal_list = item.get("container-title", [])
        journal = journal_list[0] if journal_list else ""

        citations = item.get("is-referenced-by-count", 0) or 0

        direct = is_direct_breed_mention(title, abstract)
        indirect = not direct and is_indirect_relevance(title, abstract)
        quote = extract_quote(title, abstract)

        credibility = calculate_credibility(
            source="crossref",
            doi=doi,
            year=year,
            citations=citations,
            title=title,
            abstract=abstract,
            journal=journal,
        )

        interpretation = ""
        if indirect:
            interpretation = (
                "⚠️ Косвенное доказательство: метаданные Crossref не подтверждают "
                "прямое превосходство BSH, но публикация релевантна теме."
            )
        elif not direct:
            interpretation = (
                "⚠️ Прямое упоминание British Shorthair в метаданных не обнаружено."
            )

        return Article(
            title=title,
            authors=authors,
            year=year,
            abstract=abstract or "Аннотация недоступна в Crossref.",
            abstract_ru="",
            url=url,
            doi=doi,
            source="crossref",
            credibility_score=credibility,
            quote=quote,
            topic=topic,
            is_indirect=indirect or not direct,
            interpretation=interpretation,
            citations=citations,
            journal=journal,
            search_query=query,
        )
    except Exception as exc:
        logger.warning("Crossref: ошибка парсинга: %s", exc)
        return None
