"""
Поиск через Google Scholar (парсинг HTML).
Внимание: Scholar может блокировать частые запросы — предусмотрена обработка ошибок.
"""

import logging
import re
import time
from typing import Optional
from urllib.parse import quote_plus, urljoin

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

SCHOLAR_URL = "https://scholar.google.com/scholar"


def search_scholar(query: str, topic: str = "general", max_results: int = 5) -> list[Article]:
    """
    Парсит результаты Google Scholar.
    При блокировке или пустом ответе возвращает пустой список.
    """
    articles: list[Article] = []
    try:
        params = {
            "q": query,
            "hl": "en",
            "num": min(max_results, 10),
        }
        headers = {
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
        }
        resp = requests.get(
            SCHOLAR_URL,
            params=params,
            headers=headers,
            timeout=REQUEST_TIMEOUT,
        )

        # Scholar часто отвечает 429 или капчей
        if resp.status_code == 429:
            logger.warning("Google Scholar: rate limit (429) для '%s'", query)
            return []

        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        results = soup.select("div.gs_ri")

        if not results:
            logger.info("Google Scholar: пустой результат для '%s'", query)
            return []

        for result in results[:max_results]:
            art = _parse_scholar_result(result, topic, query)
            if art:
                articles.append(art)

        # Небольшая пауза между запросами — снижает риск блокировки
        time.sleep(1)

    except requests.Timeout:
        logger.error("Google Scholar: таймаут для '%s'", query)
    except requests.RequestException as exc:
        logger.error("Google Scholar: ошибка '%s': %s", query, exc)

    return articles


def _parse_scholar_result(result, topic: str, query: str) -> Optional[Article]:
    try:
        title_elem = result.select_one("h3.gs_rt a") or result.select_one("h3 a")
        if not title_elem:
            return None

        title = title_elem.get_text(strip=True)
        url = title_elem.get("href", "")
        if url and not url.startswith("http"):
            url = urljoin(SCHOLAR_URL, url)

        # Авторы, журнал, год — в блоке gs_a
        meta_elem = result.select_one(".gs_a")
        meta_text = meta_elem.get_text() if meta_elem else ""
        authors, year, journal = _parse_meta(meta_text)

        # Сниппет (краткое описание)
        snippet_elem = result.select_one(".gs_rs")
        abstract = snippet_elem.get_text(strip=True) if snippet_elem else ""

        # Цитируемость из нижней панели
        citations = 0
        cite_elem = result.select_one(".gs_fl a")
        if cite_elem:
            cite_match = re.search(r"Cited by (\d+)", cite_elem.get_text())
            if cite_match:
                citations = int(cite_match.group(1))

        # DOI из URL или текста
        doi = _extract_doi_from_text(url + " " + abstract + " " + meta_text)

        direct = is_direct_breed_mention(title, abstract)
        indirect = not direct and is_indirect_relevance(title, abstract)
        quote = extract_quote(title, abstract)

        credibility = calculate_credibility(
            source="scholar",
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
                "⚠️ Косвенное доказательство (Google Scholar): сниппет не подтверждает "
                "прямое превосходство BSH."
            )
        elif not direct:
            interpretation = "⚠️ British Shorthair не упоминается напрямую в сниппете."

        return Article(
            title=title,
            authors=authors,
            year=year,
            abstract=abstract or "Аннотация недоступна (только сниппет Scholar).",
            abstract_ru="",
            url=url,
            doi=doi,
            source="scholar",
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
        logger.warning("Google Scholar: ошибка парсинга: %s", exc)
        return None


def _parse_meta(meta_text: str) -> tuple[str, Optional[int], str]:
    """Разбирает строку вида 'Author - Journal, 2020 - publisher'."""
    authors = ""
    year = None
    journal = ""

    # Год
    year_match = re.search(r"\b(19|20)\d{2}\b", meta_text)
    if year_match:
        year = int(year_match.group())

    parts = meta_text.split(" - ")
    if parts:
        authors = parts[0].strip()
    if len(parts) > 1:
        journal = parts[1].split(",")[0].strip()

    return authors, year, journal


def _extract_doi_from_text(text: str) -> Optional[str]:
    match = re.search(r"10\.\d{4,}/[^\s]+", text)
    return match.group().rstrip(".,)") if match else None
