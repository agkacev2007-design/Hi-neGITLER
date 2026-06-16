"""
SQLite-кэш для найденных статей.
Хранит результаты поиска 24 часа, чтобы не дублировать запросы к внешним API.
"""

import json
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from config import CACHE_TTL_SECONDS, DB_PATH


@dataclass
class Article:
    """Модель научной статьи."""

    title: str
    authors: str
    year: Optional[int]
    abstract: str  # оригинальная аннотация
    abstract_ru: str  # перевод на русский
    url: str
    doi: Optional[str]
    source: str  # pubmed, crossref, scholar, researchgate
    credibility_score: float  # 1–10
    quote: str  # цитата/фрагмент о преимуществах породы
    topic: str  # тема поиска
    is_indirect: bool = False  # косвенное ли доказательство
    interpretation: str = ""  # пояснение при косвенных данных
    citations: int = 0
    journal: str = ""
    search_query: str = ""  # внутренний запрос, которым найдена статья

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Article":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


def _init_db(conn: sqlite3.Connection) -> None:
    """Создаёт таблицы при первом запуске."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            authors TEXT,
            year INTEGER,
            abstract TEXT,
            abstract_ru TEXT,
            url TEXT,
            doi TEXT,
            source TEXT,
            credibility_score REAL,
            quote TEXT,
            topic TEXT,
            is_indirect INTEGER DEFAULT 0,
            interpretation TEXT,
            citations INTEGER DEFAULT 0,
            journal TEXT,
            search_query TEXT,
            created_at REAL NOT NULL,
            UNIQUE(doi) ON CONFLICT REPLACE,
            UNIQUE(url) ON CONFLICT REPLACE
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS search_cache (
            cache_key TEXT PRIMARY KEY,
            article_ids TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    conn.commit()


@contextmanager
def get_connection():
    """Контекстный менеджер для подключения к БД."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        _init_db(conn)
        yield conn
    finally:
        conn.close()


def _is_fresh(created_at: float) -> bool:
    return (time.time() - created_at) < CACHE_TTL_SECONDS


def save_articles(articles: list[Article]) -> list[int]:
    """Сохраняет статьи в БД, возвращает их id."""
    ids: list[int] = []
    now = time.time()
    with get_connection() as conn:
        for art in articles:
            cursor = conn.execute(
                """
                INSERT OR REPLACE INTO articles
                (title, authors, year, abstract, abstract_ru, url, doi, source,
                 credibility_score, quote, topic, is_indirect, interpretation,
                 citations, journal, search_query, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    art.title,
                    art.authors,
                    art.year,
                    art.abstract,
                    art.abstract_ru,
                    art.url,
                    art.doi,
                    art.source,
                    art.credibility_score,
                    art.quote,
                    art.topic,
                    int(art.is_indirect),
                    art.interpretation,
                    art.citations,
                    art.journal,
                    art.search_query,
                    now,
                ),
            )
            ids.append(cursor.lastrowid or 0)
        conn.commit()
    return ids


def get_cached_search(cache_key: str) -> Optional[list[Article]]:
    """Возвращает кэшированные статьи по ключу поиска, если не устарели."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT article_ids, created_at FROM search_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()
        if not row or not _is_fresh(row["created_at"]):
            return None

        article_ids = json.loads(row["article_ids"])
        if not article_ids:
            return []

        placeholders = ",".join("?" * len(article_ids))
        rows = conn.execute(
            f"SELECT * FROM articles WHERE id IN ({placeholders})",
            article_ids,
        ).fetchall()

        return [_row_to_article(r) for r in rows]


def cache_search(cache_key: str, article_ids: list[int]) -> None:
    """Кэширует связь поискового запроса со списком id статей."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO search_cache (cache_key, article_ids, created_at)
            VALUES (?, ?, ?)
            """,
            (cache_key, json.dumps(article_ids), time.time()),
        )
        conn.commit()


def _row_to_article(row: sqlite3.Row) -> Article:
    return Article(
        title=row["title"],
        authors=row["authors"] or "",
        year=row["year"],
        abstract=row["abstract"] or "",
        abstract_ru=row["abstract_ru"] or "",
        url=row["url"] or "",
        doi=row["doi"],
        source=row["source"] or "",
        credibility_score=row["credibility_score"] or 0.0,
        quote=row["quote"] or "",
        topic=row["topic"] or "",
        is_indirect=bool(row["is_indirect"]),
        interpretation=row["interpretation"] or "",
        citations=row["citations"] or 0,
        journal=row["journal"] or "",
        search_query=row["search_query"] or "",
    )


def get_recent_articles(limit: int = 5) -> list[Article]:
    """Последние найденные статьи (не старше 24 ч)."""
    cutoff = time.time() - CACHE_TTL_SECONDS
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM articles
            WHERE created_at >= ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (cutoff, limit),
        ).fetchall()
        return [_row_to_article(r) for r in rows]


def get_random_article() -> Optional[Article]:
    """Случайная статья из актуального кэша."""
    cutoff = time.time() - CACHE_TTL_SECONDS
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM articles
            WHERE created_at >= ?
            ORDER BY RANDOM()
            LIMIT 1
            """,
            (cutoff,),
        ).fetchone()
        return _row_to_article(row) if row else None


def get_top_articles(limit: int = 3) -> list[Article]:
    """Топ статей по метрике убедительности."""
    cutoff = time.time() - CACHE_TTL_SECONDS
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM articles
            WHERE created_at >= ?
            ORDER BY credibility_score DESC, year DESC, citations DESC
            LIMIT ?
            """,
            (cutoff, limit),
        ).fetchall()
        return [_row_to_article(r) for r in rows]


def get_all_cached_articles() -> list[Article]:
    """Все актуальные статьи в кэше."""
    cutoff = time.time() - CACHE_TTL_SECONDS
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM articles WHERE created_at >= ? ORDER BY credibility_score DESC",
            (cutoff,),
        ).fetchall()
        return [_row_to_article(r) for r in rows]


def cleanup_expired() -> int:
    """Удаляет устаревшие записи. Возвращает число удалённых."""
    cutoff = time.time() - CACHE_TTL_SECONDS
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM articles WHERE created_at < ?", (cutoff,))
        conn.execute("DELETE FROM search_cache WHERE created_at < ?", (cutoff,))
        conn.commit()
        return cur.rowcount
