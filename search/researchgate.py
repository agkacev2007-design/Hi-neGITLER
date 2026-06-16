"""
Поиск на ResearchGate (ограниченный парсинг).
ResearchGate активно защищается — результаты могут быть неполными.
"""

import logging
import re
from typing import Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from config import REQUEST_TIMEOUT, USER_AGENT
from database import Article
from scoring import (
    calculate_credibility,
    extract_quote,
    is_direct_breed_mention,
    is_indirect_relevance,
)

logger = logging.getLogger(__name__)

RG_SEARCH_URL = "https://www.researchgate.net/search/publication"


def search_researchgate(
    query: str, topic: str = "general", max_results: int = 3
) -> list[Article]:
    """
    Пытается найти публикации на ResearchGate.
    При блокировке возвращает пустой список без падения.
    """
    articles: list[Article] = []
    try:
        params = {"q": query}
        headers = {
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        }
        resp = requests.get(
            RG_SEARCH_URL,
            params=params,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
        )

        if resp.status_code in (403, 429):
            logger.warning("ResearchGate: доступ ограничен (%s)", resp.status_code)
            return []

        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Селекторы могут меняться — используем несколько вариантов
        items = soup.select(
            "div[data-test='search-result'], "
            "div.nova-legacy-v-publication-item, "
            "div.publication-item"
        )

        for item in items[:max_results]:
            art = _parse_rg_item(item, topic, query)
            if art:
                articles.append(art)

    except requests.Timeout:
        logger.error("ResearchGate: таймаут для '%s'", query)
    except requests.RequestException as exc:
        logger.error("ResearchGate: ошибка '%s': %s", query, exc)

    return articles


def _parse_rg_item(item, topic: str, query: str) -> Optional[Article]:
    try:
        title_elem = item.select_one("a[href*='/publication/']") or item.select_one("h3 a")
        if not title_elem:
            return None

        title = title_elem.get_text(strip=True)
        href = title_elem.get("href", "")
        url = href if href.startswith("http") else f"https://www.researchgate.net{href}"

        authors_elem = item.select_one(".nova-legacy-v-publication-item__person-list")
        authors = authors_elem.get_text(strip=True) if authors_elem else ""

        abstract_elem = item.select_one(
            ".nova-legacy-v-publication-item__description, .research-detail-header-section__description"
        )
        abstract = abstract_elem.get_text(strip=True) if abstract_elem else ""

        year = None
        year_match = re.search(r"\b(19|20)\d{2}\b", item.get_text())
        if year_match:
            year = int(year_match.group())

        doi = _extract_doi(item.get_text())

        direct = is_direct_breed_mention(title, abstract)
        indirect = not direct and is_indirect_relevance(title, abstract)
        quote = extract_quote(title, abstract)

        credibility = calculate_credibility(
            source="researchgate",
            doi=doi,
            year=year,
            citations=0,
            title=title,
            abstract=abstract,
        )

        interpretation = (
            "⚠️ ResearchGate: данные могут быть неполными. "
            "Проверьте оригинал по ссылке."
        )
        if indirect:
            interpretation += " Косвенная релевантность к BSH."

        return Article(
            title=title,
            authors=authors,
            year=year,
            abstract=abstract or "Аннотация недоступна на ResearchGate.",
            abstract_ru="",
            url=url,
            doi=doi,
            source="researchgate",
            credibility_score=credibility,
            quote=quote,
            topic=topic,
            is_indirect=indirect or not direct,
            interpretation=interpretation,
            search_query=query,
        )
    except Exception as exc:
        logger.warning("ResearchGate: ошибка парсинга: %s", exc)
        return None


def _extract_doi(text: str) -> Optional[str]:
    match = re.search(r"10\.\d{4,}/[^\s]+", text)
    return match.group().rstrip(".,)") if match else None
