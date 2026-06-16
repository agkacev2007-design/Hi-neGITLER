"""
Поиск статей через PubMed E-utilities API (бесплатный, без ключа).
Подходит для исследований здоровья и генетики кошек.
"""

import logging
import xml.etree.ElementTree as ET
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

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def _headers() -> dict:
    return {"User-Agent": USER_AGENT}


def search_pubmed(query: str, topic: str = "general", max_results: int = 5) -> list[Article]:
    """
    Ищет статьи в PubMed по запросу.
    Возвращает список объектов Article.
    """
    articles: list[Article] = []
    try:
        # Шаг 1: поиск PMID
        search_params = {
            "db": "pubmed",
            "term": query,
            "retmax": max_results,
            "retmode": "json",
            "sort": "relevance",
        }
        resp = requests.get(
            ESEARCH_URL, params=search_params, headers=_headers(), timeout=REQUEST_TIMEOUT
        )
        resp.raise_for_status()
        pmids = resp.json().get("esearchresult", {}).get("idlist", [])
        if not pmids:
            return []

        # Шаг 2: получение полных записей
        fetch_params = {
            "db": "pubmed",
            "id": ",".join(pmids),
            "retmode": "xml",
        }
        fetch_resp = requests.get(
            EFETCH_URL, params=fetch_params, headers=_headers(), timeout=REQUEST_TIMEOUT
        )
        fetch_resp.raise_for_status()
        articles = _parse_pubmed_xml(fetch_resp.text, topic, query)

    except requests.Timeout:
        logger.error("PubMed: таймаут для запроса '%s'", query)
    except requests.RequestException as exc:
        logger.error("PubMed: ошибка запроса '%s': %s", query, exc)
    except (KeyError, ValueError, ET.ParseError) as exc:
        logger.error("PubMed: ошибка разбора '%s': %s", query, exc)

    return articles


def _parse_pubmed_xml(xml_text: str, topic: str, query: str) -> list[Article]:
    """Парсит XML-ответ PubMed."""
    articles: list[Article] = []
    root = ET.fromstring(xml_text)

    for article_elem in root.findall(".//PubmedArticle"):
        try:
            medline = article_elem.find("MedlineCitation")
            if medline is None:
                continue

            pmid_elem = medline.find("PMID")
            pmid = pmid_elem.text if pmid_elem is not None else ""

            article_data = medline.find("Article")
            if article_data is None:
                continue

            title_elem = article_data.find("ArticleTitle")
            title = _elem_text(title_elem) or "Без названия"

            # Аннотация
            abstract_parts = []
            for abs_elem in article_data.findall(".//AbstractText"):
                label = abs_elem.get("Label", "")
                text = _elem_text(abs_elem) or ""
                if label:
                    abstract_parts.append(f"{label}: {text}")
                else:
                    abstract_parts.append(text)
            abstract = " ".join(abstract_parts)

            # Авторы
            authors_list = []
            for author in article_data.findall(".//Author"):
                last = author.find("LastName")
                fore = author.find("ForeName")
                if last is not None and last.text:
                    name = last.text
                    if fore is not None and fore.text:
                        name = f"{fore.text} {name}"
                    authors_list.append(name)
            authors = ", ".join(authors_list[:5])
            if len(authors_list) > 5:
                authors += " et al."

            # Год
            year = _extract_year(article_data)

            # DOI
            doi = _extract_doi(article_elem)

            url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else ""
            if doi:
                url = f"https://doi.org/{doi}"

            journal_elem = article_data.find(".//Journal/Title")
            journal = _elem_text(journal_elem) or ""

            direct = is_direct_breed_mention(title, abstract)
            indirect = not direct and is_indirect_relevance(title, abstract)
            quote = extract_quote(title, abstract)

            credibility = calculate_credibility(
                source="pubmed",
                doi=doi,
                year=year,
                citations=0,
                title=title,
                abstract=abstract,
                journal=journal,
            )

            interpretation = ""
            if indirect:
                interpretation = (
                    "⚠️ Косвенное доказательство: статья не утверждает напрямую "
                    "превосходство British Shorthair, но содержит релевантные данные "
                    "о здоровье/поведении кошек, применимые к оценке породы."
                )
            elif not direct and not quote:
                interpretation = (
                    "⚠️ Слабая связь с породой: исследование может касаться кошек "
                    "в целом. Интерпретация в пользу BSH требует осторожности."
                )

            articles.append(
                Article(
                    title=title,
                    authors=authors,
                    year=year,
                    abstract=abstract,
                    abstract_ru="",  # заполняется позже при агрегации
                    url=url,
                    doi=doi,
                    source="pubmed",
                    credibility_score=credibility,
                    quote=quote,
                    topic=topic,
                    is_indirect=indirect or (not direct),
                    interpretation=interpretation,
                    journal=journal,
                    search_query=query,
                )
            )
        except Exception as exc:
            logger.warning("PubMed: ошибка парсинга записи: %s", exc)

    return articles


def _elem_text(elem) -> Optional[str]:
    if elem is None:
        return None
    return "".join(elem.itertext()).strip() or None


def _extract_year(article_data) -> Optional[int]:
    for tag in ("PubDate/Year", "Journal/JournalIssue/PubDate/Year"):
        year_elem = article_data.find(tag)
        if year_elem is not None and year_elem.text:
            try:
                return int(year_elem.text[:4])
            except ValueError:
                pass
    return None


def _extract_doi(article_elem) -> Optional[str]:
    for id_elem in article_elem.findall(".//ArticleId"):
        if id_elem.get("IdType") == "doi" and id_elem.text:
            return id_elem.text
    return None
