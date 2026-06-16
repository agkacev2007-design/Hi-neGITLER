"""
Расчёт метрики «убедительности» (1–10) для научных статей.

Шкала учитывает:
- тип источника (PubMed/Crossref выше, чем парсинг Scholar/ResearchGate);
- наличие DOI;
- год публикации;
- цитируемость (если доступна);
- релевантность British Shorthair в тексте.
"""

import re
from typing import Optional

# Веса источников
SOURCE_WEIGHTS = {
    "pubmed": 2.5,
    "crossref": 2.0,
    "scholar": 1.5,
    "researchgate": 1.0,
}

# Ключевые слова прямого упоминания породы
BREED_KEYWORDS = [
    r"british\s+shorthair",
    r"british\s+short[\s-]?hair",
    r"британск\w*\s+короткош[ёе]рстн",
    r"британск\w*\s+кошк",
    r"british\s+cat",
]

# Ключевые слова косвенной релевантности (сравнение пород, здоровье кошек)
INDIRECT_KEYWORDS = [
    r"breed",
    r"пород",
    r"feline",
    r"cat\s+health",
    r"temperament",
    r"genetic",
    r"морфолог",
]


def _contains_pattern(text: str, patterns: list[str]) -> bool:
    text_lower = text.lower()
    return any(re.search(p, text_lower, re.IGNORECASE) for p in patterns)


def is_direct_breed_mention(title: str, abstract: str) -> bool:
    """Проверяет, упоминается ли British Shorthair напрямую."""
    combined = f"{title} {abstract}"
    return _contains_pattern(combined, BREED_KEYWORDS)


def is_indirect_relevance(title: str, abstract: str) -> bool:
    """Косвенная релевантность — исследование о породах кошек без прямого BSH."""
    combined = f"{title} {abstract}"
    if is_direct_breed_mention(title, abstract):
        return False
    return _contains_pattern(combined, INDIRECT_KEYWORDS)


def extract_quote(title: str, abstract: str) -> str:
    """
    Извлекает наиболее релевантное предложение из аннотации.
    Если прямого утверждения о превосходстве нет — возвращает пустую строку
    или наиболее релевантный фрагмент с пометкой.
    """
    if not abstract:
        return ""

    sentences = re.split(r"(?<=[.!?])\s+", abstract.strip())
    best = ""
    best_score = 0

    for sent in sentences:
        score = 0
        sent_lower = sent.lower()
        if _contains_pattern(sent, BREED_KEYWORDS):
            score += 3
        for word in ("advantage", "benefit", "superior", "best", "excellent",
                     "low prevalence", "friendly", "calm", "healthy",
                     "преимущ", "лучш", "здоров", "спокойн", "дружелюб"):
            if word in sent_lower:
                score += 1
        if score > best_score:
            best_score = score
            best = sent

    return best if best_score >= 2 else ""


def calculate_credibility(
    source: str,
    doi: Optional[str],
    year: Optional[int],
    citations: int,
    title: str,
    abstract: str,
    journal: str = "",
) -> float:
    """
    Возвращает оценку от 1.0 до 10.0.
    """
    score = 3.0  # базовая оценка за наличие публикации

    # Источник
    score += SOURCE_WEIGHTS.get(source, 0.5)

    # DOI — признак рецензируемой публикации
    if doi:
        score += 1.5

    # Год публикации
    if year:
        if year >= 2020:
            score += 1.5
        elif year >= 2015:
            score += 1.0
        elif year >= 2010:
            score += 0.5

    # Цитируемость (логарифмическая шкала)
    if citations > 0:
        import math
        score += min(2.0, math.log10(citations + 1))

    # Прямое упоминание породы
    if is_direct_breed_mention(title, abstract):
        score += 1.5
    elif is_indirect_relevance(title, abstract):
        score += 0.5

    # Наличие журнала
    if journal:
        score += 0.3

    return round(min(10.0, max(1.0, score)), 1)
