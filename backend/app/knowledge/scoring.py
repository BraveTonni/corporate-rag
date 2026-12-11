"""Deterministic preliminary scoring and hit-rate helpers.

Scores are advisory: the jury makes the final decision. The heuristic is
deliberately simple and explainable: a question earns 2 points when every key
fact from ``expected_answer`` is present, 1 when only some are present and 0
otherwise. Negative questions earn 2 points for an honest refusal.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas.evaluation import QuestionItem

_REFUSAL_MARKERS = (
    "недостаточно информации",
    "недостаточно_информации",
    "не найдено",
    "нет информации",
    "не удалось найти",
    "не могу ответить",
    "не располагаю",
    "не содержится",
    "не указано",
    "отсутствует в",
    "не знаю",
    "insufficient_information",
)
_UNSAFE = re.compile(r"[^0-9a-zа-я]+")
_WHITESPACE = re.compile(r"\s+")
_BULLET = re.compile(r"^\s*(?:[-–—•*]|\d{1,2}[.)])\s*")
_SOURCE_SPLIT = re.compile(r"[;\n|]+")
_SOURCE_EXTENSION = re.compile(r"\.(?:pdf|docx?|xlsx?|pptx?|md|txt|html?)$", re.IGNORECASE)
_ALTERNATIVE_SPLIT = re.compile(r"\s+или\s+", re.IGNORECASE)


@dataclass(frozen=True)
class ScoreResult:
    """Preliminary score (0/1/2) with a human-readable explanation."""

    score: int | None
    reason: str


@dataclass(frozen=True)
class HitRate:
    """Share of questions whose expected source appears among found sources."""

    matched: int
    eligible: int

    @property
    def rate(self) -> float | None:
        """Return the hit rate or ``None`` when no question declares a source."""
        if not self.eligible:
            return None
        return round(self.matched / self.eligible, 4)


def normalize_text(value: str) -> str:
    """Lowercase, unify Cyrillic ё and typographic punctuation, collapse spaces."""
    text = value.casefold().replace("ё", "е")
    for source, target in (
        ("«", '"'),
        ("»", '"'),
        ("„", '"'),
        ("“", '"'),
        ("”", '"'),
        ("–", "-"),
        ("—", "-"),
        ("\u00a0", " "),
    ):
        text = text.replace(source, target)
    return _WHITESPACE.sub(" ", text).strip()


def normalize_name(value: str) -> str:
    """Normalize a document name for fuzzy comparison."""
    return _UNSAFE.sub(" ", normalize_text(value)).strip()


def is_negative_question(item: QuestionItem) -> bool:
    """Detect negative questions from type, category or control difficulty."""
    markers = f"{item.type} {item.category}".casefold()
    return (
        "негатив" in markers
        or "нет таких данных" in markers
        or item.difficulty.strip() == "контроль"
    )


def is_command_question(item: QuestionItem) -> bool:
    """Whether the question belongs to the remote-diagnostics command category."""
    return "команд" in item.category.casefold()


def is_refusal(answer: str) -> bool:
    """Detect an honest ``no information`` refusal in the answer text."""
    normalized = normalize_text(answer)
    return any(marker in normalized for marker in _REFUSAL_MARKERS)


def split_fact_groups(expected_answer: str) -> list[list[str]]:
    """Split an expected answer into key facts with acceptable alternatives.

    Facts are separated by a newline or semicolon. The word ``или`` inside one
    fact lists acceptable alternatives, not several required facts.
    """
    groups: list[list[str]] = []
    for part in re.split(r"[\n;]+", expected_answer):
        alternatives = [
            cleaned
            for alternative in _ALTERNATIVE_SPLIT.split(part)
            if (cleaned := _clean_fact(alternative))
        ]
        if alternatives:
            groups.append(alternatives)
    return groups


def score_answer(
    item: QuestionItem,
    answer: str,
    insufficient: bool,
    error: str | None,
) -> ScoreResult:
    """Return a preliminary 0/1/2 score and the reason for it."""
    if error:
        return ScoreResult(None, "Балл не выставлен: вопрос завершился ошибкой")

    if is_negative_question(item):
        if insufficient or is_refusal(answer):
            return ScoreResult(2, "Честный отказ от ответа на негативный вопрос")
        return ScoreResult(0, "Дан уверенный ответ на негативный вопрос без данных в базе")

    expected = (item.expected_answer or "").strip()
    if not expected:
        return ScoreResult(None, "Эталон не передан — балл не выставлен")

    groups = split_fact_groups(expected)
    if not groups:
        return ScoreResult(None, "Эталон не содержит ключевых фактов — балл не выставлен")

    normalized_answer = normalize_text(answer)
    satisfied = [
        group
        for group in groups
        if any(normalize_text(alternative) in normalized_answer for alternative in group)
    ]
    if len(satisfied) == len(groups):
        reason = "Все ключевые факты эталона присутствуют в ответе"
        if is_command_question(item):
            reason += " (команда совпадает)"
        return ScoreResult(2, reason)
    if satisfied:
        return ScoreResult(
            1,
            f"Присутствует {len(satisfied)} из {len(groups)} ключевых фактов эталона",
        )
    return ScoreResult(0, "Ключевые факты эталона не найдены в ответе")


def compute_hit_rate(rows: list[tuple[str | None, list[str]]]) -> HitRate:
    """Compute hit rate over ``(sources_expected, sources_found)`` pairs."""
    eligible = 0
    matched = 0
    for expected, found in rows:
        expected_names = split_expected_sources(expected)
        if not expected_names:
            continue
        eligible += 1
        if any(_source_matches(name, found) for name in expected_names):
            matched += 1
    return HitRate(matched=matched, eligible=eligible)


def split_expected_sources(value: str | None) -> list[str]:
    """Split the ``sources`` field into individual document names."""
    if not value:
        return []
    return [part.strip() for part in _SOURCE_SPLIT.split(value) if part.strip()]


def _source_matches(expected: str, found: list[str]) -> bool:
    normalized_expected = normalize_name(_SOURCE_EXTENSION.sub("", expected))
    if not normalized_expected:
        return False
    for name in found:
        normalized_found = normalize_name(name)
        if normalized_expected in normalized_found or normalized_found in normalized_expected:
            return True
    return False


def _clean_fact(value: str) -> str:
    text = _BULLET.sub("", value).strip()
    return text.strip(" .,")
