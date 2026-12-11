"""Tests for preliminary scoring and hit-rate helpers."""

import pytest

from app.knowledge.scoring import (
    compute_hit_rate,
    is_command_question,
    is_negative_question,
    is_refusal,
    normalize_name,
    normalize_text,
    score_answer,
    split_expected_sources,
    split_fact_groups,
)
from app.schemas.evaluation import QuestionItem


def item(**overrides: object) -> QuestionItem:
    """Build a fact question with sensible defaults."""
    payload: dict[str, object] = {
        "id": 1,
        "question": "Вопрос?",
        "category": "Прочее",
        "difficulty": "базовый",
        "type": "факт",
        "expected_answer": "pwd 00000",
    }
    payload.update(overrides)
    return QuestionItem.model_validate(payload)


def test_normalizers_unify_case_spaces_and_punctuation() -> None:
    # Assert
    assert normalize_text("  ЁЖИК — «тест»  ") == 'ежик - "тест"'
    assert normalize_name("Комманды для удалённой диагностики.xlsx") == (
        "комманды для удаленной диагностики xlsx"
    )


def test_split_fact_groups_supports_alternatives_and_bullets() -> None:
    # Act
    groups = split_fact_groups("1) pwd 00000\n- get server 0 или get serverip; reset")

    # Assert
    assert groups == [["pwd 00000"], ["get server 0", "get serverip"], ["reset"]]


def test_score_exact_answer_gets_two_points() -> None:
    # Act
    result = score_answer(item(), "Нужно выполнить pwd 00000.", insufficient=False, error=None)

    # Assert
    assert result.score == 2


def test_command_answer_reason_mentions_exact_command() -> None:
    # Act
    result = score_answer(
        item(category="Команды удалённой диагностики"),
        "pwd 00000",
        insufficient=False,
        error=None,
    )

    # Assert
    assert result.score == 2
    assert "команда совпадает" in result.reason


def test_partial_answer_gets_one_point() -> None:
    # Act
    result = score_answer(
        item(expected_answer="pwd 00000\nrebootall"),
        "pwd 00000",
        insufficient=False,
        error=None,
    )

    # Assert
    assert result.score == 1
    assert "1 из 2" in result.reason


def test_wrong_answer_gets_zero_points() -> None:
    # Act
    result = score_answer(item(), "rebootall", insufficient=False, error=None)

    # Assert
    assert result.score == 0


def test_alternative_fact_counts_as_satisfied() -> None:
    # Act
    result = score_answer(
        item(expected_answer="get server 0 или get serverip"),
        "Используйте get serverip.",
        insufficient=False,
        error=None,
    )

    # Assert
    assert result.score == 2


def test_error_skips_scoring() -> None:
    # Act
    result = score_answer(item(), "", insufficient=False, error="timeout")

    # Assert
    assert result.score is None
    assert "ошибкой" in result.reason


def test_missing_expected_answer_skips_scoring() -> None:
    # Act
    result = score_answer(item(expected_answer=None), "что-то", insufficient=False, error=None)

    # Assert
    assert result.score is None


def test_empty_expected_facts_skip_scoring() -> None:
    # Act
    result = score_answer(item(expected_answer=" ; ; "), "что-то", insufficient=False, error=None)

    # Assert
    assert result.score is None
    assert "не содержит ключевых фактов" in result.reason


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"type": "негативный"}, True),
        ({"category": "Контроль: нет таких данных"}, True),
        ({"difficulty": "контроль"}, True),
        ({"category": "Прочее"}, False),
    ],
)
def test_negative_question_detection(overrides: dict[str, object], expected: bool) -> None:
    # Act / Assert
    assert is_negative_question(item(**overrides)) is expected


def test_negative_question_scores_refusal_as_two() -> None:
    # Act
    result = score_answer(
        item(type="негативный", expected_answer=None),
        "В базе знаний не найдено информации.",
        insufficient=True,
        error=None,
    )

    # Assert
    assert result.score == 2


def test_negative_question_scores_confident_answer_as_zero() -> None:
    # Act
    result = score_answer(
        item(type="негативный", expected_answer=None),
        "Galileosky 7x поддерживает LoRaWAN.",
        insufficient=False,
        error=None,
    )

    # Assert
    assert result.score == 0


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("НЕДОСТАТОЧНО_ИНФОРМАЦИИ", True),
        ("В документах недостаточно информации", True),
        ("Точных данных нет, не могу ответить", True),
        ("Команда pwd 00000", False),
    ],
)
def test_refusal_detection(answer: str, expected: bool) -> None:
    # Assert
    assert is_refusal(answer) is expected


def test_command_question_detection() -> None:
    # Assert
    assert is_command_question(item(category="Команды удалённой диагностики")) is True
    assert is_command_question(item(category="Прочее")) is False


def test_split_expected_sources() -> None:
    # Assert
    assert split_expected_sources(None) == []
    assert split_expected_sources("a.xlsx; b.pdf|c.docx\n") == ["a.xlsx", "b.pdf", "c.docx"]


def test_hit_rate_counts_matching_documents() -> None:
    # Act
    hit = compute_hit_rate(
        [
            (
                "Комманды для удаленной диагностики.xlsx",
                ["Комманды для удаленной диагностики — чанк 2"],
            ),
            ("manual.pdf", ["Другой документ — чанк 1"]),
            ("", ["Игнорируется"]),
        ]
    )

    # Assert
    assert hit.matched == 1
    assert hit.eligible == 2
    assert hit.rate == 0.5


def test_hit_rate_without_expected_sources_is_none() -> None:
    # Act
    hit = compute_hit_rate([(None, ["doc"])])

    # Assert
    assert hit.eligible == 0
    assert hit.rate is None


def test_hit_rate_ignores_empty_expected_name() -> None:
    # Act
    hit = compute_hit_rate([("   ", ["doc"])])

    # Assert
    assert hit.eligible == 0


def test_hit_rate_counts_extension_only_name_as_miss() -> None:
    # Act
    hit = compute_hit_rate([(".pdf", ["doc"])])

    # Assert
    assert hit.eligible == 1
    assert hit.rate == 0.0


def test_hit_rate_matches_partial_names() -> None:
    # Act
    hit = compute_hit_rate([("Смарт", ["SMART S-2435 — чанк 1"])])

    # Assert
    assert hit.rate == 0.0
