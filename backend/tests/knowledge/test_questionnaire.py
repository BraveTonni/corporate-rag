"""Tests for loading check-question sets from xlsx and jsonl."""

import io
import json

import pytest
from openpyxl import Workbook

from app.core.exceptions import BadRequestError
from app.knowledge.questionnaire import (
    _as_text,
    _coerce_id,
    _match_field,
    _row_to_record,
    load_questions,
)


def xlsx_bytes(rows: list[list[object]]) -> bytes:
    """Build a one-sheet workbook from a list of rows."""
    workbook = Workbook()
    worksheet = workbook.active
    for row in rows:
        worksheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_loads_organizer_style_xlsx_with_headers_in_any_order() -> None:
    # Arrange
    content = xlsx_bytes(
        [
            ["№", "Вопрос", "Категория", "Сложность", "Тип", "Ожидаемый ответ", "Источник(и)"],
            [
                1,
                "Какая команда для авторизации?",
                "Команды удалённой диагностики",
                "базовый",
                "факт",
                "pwd 00000",
                "Комманды.xlsx",
            ],
            [
                2,
                "Есть ли данные о Луне?",
                "Контроль: нет таких данных",
                "контроль",
                "негативный",
                None,
                None,
            ],
        ]
    )

    # Act
    items = load_questions("questions.xlsx", content, max_questions=50)

    # Assert
    assert [item.id for item in items] == [1, 2]
    assert items[0].question == "Какая команда для авторизации?"
    assert items[0].expected_answer == "pwd 00000"
    assert items[0].sources == "Комманды.xlsx"
    assert items[1].type == "негативный"
    assert items[1].expected_answer is None


def test_xlsx_question_column_may_come_first() -> None:
    # Arrange
    content = xlsx_bytes([["Вопрос", "№"], ["Первый?", 7]])

    # Act
    items = load_questions("questions.xlsx", content, max_questions=10)

    # Assert
    assert len(items) == 1
    assert items[0].id == 7


def test_xlsx_skips_blank_rows_and_uses_ordinal_ids() -> None:
    # Arrange
    content = xlsx_bytes([["№", "Вопрос"], [None, None], [None, "Без номера?"]])

    # Act
    items = load_questions("questions.xlsx", content, max_questions=10)

    # Assert
    assert len(items) == 1
    assert items[0].id == 1
    assert items[0].question == "Без номера?"


def test_loads_jsonl_and_ignores_unknown_fields() -> None:
    # Arrange
    content = (
        '{"id": 1, "question": "Первый?", "category": "A", "difficulty": "базовый", '
        '"type": "факт", "expected_answer": "да", "sources": "doc.pdf", "extra": 1}\n'
        '{"id": 2, "question": "Второй?"}\n'
    ).encode()

    # Act
    items = load_questions("questions.jsonl", content, max_questions=10)

    # Assert
    assert [item.id for item in items] == [1, 2]
    assert items[0].expected_answer == "да"
    assert items[1].type == "факт"


def test_loads_jsonl_array_and_default_ids() -> None:
    # Arrange
    content = json.dumps([{"question": "Первый?"}, {"question": "Второй?"}]).encode("utf-8")

    # Act
    items = load_questions("questions.jsonl", content, max_questions=10)

    # Assert
    assert [item.id for item in items] == [1, 2]


def test_accepts_ndjson_suffix() -> None:
    # Arrange
    content = b'{"question":"Q?"}\n'

    # Act
    items = load_questions("questions.ndjson", content, max_questions=10)

    # Assert
    assert items[0].id == 1


@pytest.mark.parametrize(
    ("filename", "content", "message"),
    [
        ("questions.txt", b"data", "Поддерживаются файлы .xlsx и .jsonl"),
        ("questions.jsonl", b"", "Файл с вопросами пуст"),
        ("questions.xlsx", b"not a zip", "Не удалось прочитать файл .xlsx"),
        ("questions.jsonl", b"{}\n", "Вопрос №1: не заполнен текст вопроса"),
        ("questions.jsonl", b"not-json\n", "Строка 1: некорректный JSON"),
        ("questions.jsonl", b"[not-json\n", "Некорректный JSON в файле вопросов"),
        ("questions.jsonl", b"123\n", "Строка 1: ожидался JSON-объект"),
        ("questions.jsonl", b"[1]\n", "Элемент 1: ожидался JSON-объект"),
        ("questions.jsonl", b'{"id":"x","question":"Q?"}\n', "некорректный id"),
        ("questions.jsonl", b'{"id":0,"question":"Q?"}\n', "id должен быть положительным"),
        ("questions.jsonl", b'{"question":"Q?"}\n' * 2, "Слишком много вопросов"),
        ("questions.jsonl", b"\xff\n", "кодировке UTF-8"),
    ],
)
def test_rejects_invalid_input(filename: str, content: bytes, message: str) -> None:
    # Act / Assert
    with pytest.raises(BadRequestError, match=message):
        load_questions(filename, content, max_questions=1)


def test_rejects_duplicate_ids() -> None:
    # Arrange
    content = b'{"id":1,"question":"Q?"}\n{"id":1,"question":"Q?"}\n'

    # Act / Assert
    with pytest.raises(BadRequestError, match="Повторяющиеся id"):
        load_questions("questions.jsonl", content, max_questions=10)


def test_rejects_json_array_that_is_not_a_list(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: force the array branch with a non-list payload.
    monkeypatch.setattr("app.knowledge.questionnaire.json.loads", lambda _value: {"a": 1})

    # Act / Assert
    with pytest.raises(BadRequestError, match="Ожидался массив JSON-объектов"):
        load_questions("questions.jsonl", b'[{"question":"Q?"}]', max_questions=10)


def test_rejects_xlsx_without_header() -> None:
    # Arrange
    content = xlsx_bytes([["Колонка"], ["значение"]])

    # Act / Assert
    with pytest.raises(BadRequestError, match="Не найдена строка заголовков"):
        load_questions("questions.xlsx", content, max_questions=10)


def test_rejects_xlsx_without_questions() -> None:
    # Arrange
    content = xlsx_bytes([["№", "Вопрос"]])

    # Act / Assert
    with pytest.raises(BadRequestError, match="ни одного вопроса"):
        load_questions("questions.xlsx", content, max_questions=10)


def test_rejects_empty_question_in_xlsx() -> None:
    # Arrange
    content = xlsx_bytes([["№", "Вопрос"], [1, None]])

    # Act / Assert
    with pytest.raises(BadRequestError, match="не заполнен текст вопроса"):
        load_questions("questions.xlsx", content, max_questions=10)


def test_rejects_too_long_question() -> None:
    # Arrange
    content = xlsx_bytes([["Вопрос"], ["а" * 4001]])

    # Act / Assert
    with pytest.raises(BadRequestError, match="некорректные данные"):
        load_questions("questions.xlsx", content, max_questions=10)


def test_match_field_variants() -> None:
    # Assert
    assert _match_field(None) is None
    assert _match_field("   ") is None
    assert _match_field("№") == "id"
    assert _match_field("№ п/п") == "id"
    assert _match_field("—") is None
    assert _match_field("Ожидаемый ответ (ключевые факты)") == "expected_answer"
    assert _match_field("Тип вопроса (обязательно)") == "type"
    assert _match_field("Неизвестная колонка") is None


def test_rejects_workbook_without_sheets(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    class EmptyWorkbook:
        worksheets: list[object] = []

        def close(self) -> None:
            return None

    monkeypatch.setattr(
        "app.knowledge.questionnaire.load_workbook",
        lambda *_args, **_kwargs: EmptyWorkbook(),
    )

    # Act / Assert
    with pytest.raises(BadRequestError, match="нет листов"):
        load_questions("questions.xlsx", b"xlsx", max_questions=10)


def test_row_to_record_ignores_missing_cells() -> None:
    # Act
    record = _row_to_record((1,), {0: "id", 1: "question"})

    # Assert
    assert record == {"id": 1}


def test_coerce_id_accepts_supported_values() -> None:
    # Assert
    assert _coerce_id(None, 3) == 3
    assert _coerce_id("", 3) == 3
    assert _coerce_id(5, 3) == 5
    assert _coerce_id(5.0, 3) == 5
    assert _coerce_id("5", 3) == 5


@pytest.mark.parametrize("value", [True, 0, -1, 5.5, {"a": 1}, "abc", "0"])
def test_coerce_id_rejects_invalid_values(value: object) -> None:
    # Act / Assert
    with pytest.raises(BadRequestError):
        _coerce_id(value, 1)


def test_as_text_handles_numbers_and_objects() -> None:
    # Assert
    assert _as_text(None) == ""
    assert _as_text(" текст ") == "текст"
    assert _as_text(5.0) == "5"
    assert _as_text({"a": 1}) == "{'a': 1}"
