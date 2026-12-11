"""Load a check-question set from xlsx or jsonl without touching service fields.

Questions are returned verbatim in the original order. ``expected_answer`` and
``sources`` are parsed for preliminary scoring only and never forwarded to the
RAG model by the evaluation service.
"""

from __future__ import annotations

import io
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from openpyxl import load_workbook
from pydantic import ValidationError

from app.core.exceptions import BadRequestError
from app.schemas.evaluation import QuestionItem

SUPPORTED_SUFFIXES = frozenset({".xlsx", ".jsonl", ".ndjson"})
MAX_HEADER_SCAN_ROWS = 10

_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "id": ("id", "номер", "номер вопроса", "п п", "n"),
    "question": ("вопрос", "question", "текст вопроса"),
    "category": ("категория", "category"),
    "difficulty": ("сложность", "difficulty"),
    "type": ("тип", "type", "тип вопроса"),
    "expected_answer": (
        "ожидаемый ответ",
        "ожидаемый ответ ключевые факты",
        "эталон",
        "эталонный ответ",
        "expected answer",
        "ключевые факты",
    ),
    "sources": ("источник", "источники", "источник и", "документ источник", "sources", "source"),
}

_ALIAS_TO_FIELD: dict[str, str] = {
    alias: field for field, aliases in _HEADER_ALIASES.items() for alias in aliases
}
_WHITESPACE = re.compile(r"\s+")


def load_questions(
    filename: str,
    content: bytes,
    max_questions: int,
) -> list[QuestionItem]:
    """Parse and validate a question file, preserving the original order."""
    if not content:
        raise BadRequestError("Файл с вопросами пуст")

    suffix = Path(filename).suffix.lower()
    if suffix == ".xlsx":
        raw_items = _load_xlsx(content)
    elif suffix in SUPPORTED_SUFFIXES:
        raw_items = _load_jsonl(content)
    else:
        raise BadRequestError("Поддерживаются файлы .xlsx и .jsonl")

    if not raw_items:
        raise BadRequestError("В файле не найдено ни одного вопроса")
    if len(raw_items) > max_questions:
        raise BadRequestError(
            f"Слишком много вопросов: {len(raw_items)}, допустимо не более {max_questions}"
        )

    items: list[QuestionItem] = []
    for position, raw in enumerate(raw_items, start=1):
        items.append(_build_item(raw, position))

    seen: set[int] = set()
    duplicates: list[int] = []
    for item in items:
        if item.id in seen:
            duplicates.append(item.id)
        seen.add(item.id)
    if duplicates:
        unique = ", ".join(str(value) for value in sorted(set(duplicates)))
        raise BadRequestError(f"Повторяющиеся id вопросов: {unique}")
    return items


def _load_xlsx(content: bytes) -> list[dict[str, Any]]:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several unrelated exception types.
        raise BadRequestError("Не удалось прочитать файл .xlsx") from exc

    try:
        worksheet = workbook.worksheets[0] if workbook.worksheets else None
        if worksheet is None:
            raise BadRequestError("В книге .xlsx нет листов")
        rows = list(worksheet.iter_rows(values_only=True))
    finally:
        workbook.close()

    header_index, columns = _find_header(rows)
    items: list[dict[str, Any]] = []
    for row_index in range(header_index + 1, len(rows)):
        row = rows[row_index]
        if _row_is_empty(row):
            continue
        record = _row_to_record(row, columns)
        if not record:  # pragma: no cover - the header always yields the question column.
            continue
        items.append(record)
    return items


def _find_header(rows: Sequence[Sequence[Any]]) -> tuple[int, dict[int, str]]:
    limit = min(len(rows), MAX_HEADER_SCAN_ROWS)
    for row_index in range(limit):
        columns = _map_columns(rows[row_index])
        if "question" in columns.values():
            return row_index, columns
    raise BadRequestError("Не найдена строка заголовков с колонкой «Вопрос»")


def _map_columns(row: Sequence[Any]) -> dict[int, str]:
    columns: dict[int, str] = {}
    for index, value in enumerate(row):
        field = _match_field(value)
        if field is not None and field not in columns.values():
            columns[index] = field
    return columns


def _match_field(value: Any) -> str | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if raw in {"№", "#"} or raw.startswith("№ "):
        return "id"

    normalized = _normalize_header(raw)
    if not normalized:
        return None
    if normalized in _ALIAS_TO_FIELD:
        return _ALIAS_TO_FIELD[normalized]
    words = normalized.split(" ")
    for size in range(min(len(words), 6), 0, -1):
        candidate = " ".join(words[:size])
        if candidate in _ALIAS_TO_FIELD and len(candidate) >= 3:
            return _ALIAS_TO_FIELD[candidate]
    return None


def _normalize_header(value: str) -> str:
    text = value.casefold().replace("ё", "е").replace("_", " ")
    text = re.sub(r"[^0-9a-zа-я ]+", " ", text)
    return _WHITESPACE.sub(" ", text).strip()


def _row_is_empty(row: Sequence[Any]) -> bool:
    return all(value is None or str(value).strip() == "" for value in row)


def _row_to_record(row: Sequence[Any], columns: Mapping[int, str]) -> dict[str, Any]:
    record: dict[str, Any] = {}
    for index, field in columns.items():
        if index < len(row):
            record[field] = row[index]
    return record


def _load_jsonl(content: bytes) -> list[dict[str, Any]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BadRequestError("Файл .jsonl должен быть в кодировке UTF-8") from exc

    stripped = text.lstrip()
    if stripped.startswith("["):
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise BadRequestError("Некорректный JSON в файле вопросов") from exc
        if not isinstance(payload, list):
            raise BadRequestError("Ожидался массив JSON-объектов")
        items = cast(list[Any], payload)
        return [_canonicalize_json_record(item, index) for index, item in enumerate(items, start=1)]

    records: list[dict[str, Any]] = []
    for line_number, line in _non_empty_lines(text):
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise BadRequestError(f"Строка {line_number}: некорректный JSON") from exc
        if not isinstance(payload, dict):
            raise BadRequestError(f"Строка {line_number}: ожидался JSON-объект")
        records.append(_canonicalize_json_record(payload, len(records) + 1))
    return records


def _non_empty_lines(text: str) -> Iterable[tuple[int, str]]:
    for line_number, line in enumerate(text.splitlines(), start=1):
        if line.strip():
            yield line_number, line


def _canonicalize_json_record(payload: Any, position: int) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise BadRequestError(f"Элемент {position}: ожидался JSON-объект")
    record: dict[str, Any] = {}
    data = cast(dict[str, Any], payload)
    for key, value in data.items():
        field = _match_field(key)
        if field is not None and field not in record:
            record[field] = value
    if "id" not in record:
        record["id"] = position
    return record


def _build_item(record: Mapping[str, Any], position: int) -> QuestionItem:
    question = _as_text(record.get("question"))
    if not question:
        raise BadRequestError(f"Вопрос №{position}: не заполнен текст вопроса")

    payload: dict[str, Any] = {
        "id": _coerce_id(record.get("id"), position),
        "question": question,
        "category": _as_text(record.get("category")),
        "difficulty": _as_text(record.get("difficulty")),
        "type": _as_text(record.get("type")) or "факт",
        "expected_answer": _as_text(record.get("expected_answer")) or None,
        "sources": _as_text(record.get("sources")) or None,
    }
    try:
        return QuestionItem.model_validate(payload)
    except ValidationError as exc:
        raise BadRequestError(f"Вопрос №{position}: некорректные данные") from exc


def _coerce_id(value: Any, fallback: int) -> int:
    if value is None or (isinstance(value, str) and not value.strip()):
        return fallback
    if isinstance(value, bool):
        raise BadRequestError(f"Вопрос №{fallback}: некорректный id")
    if isinstance(value, int):
        if value < 1:
            raise BadRequestError(f"Вопрос №{fallback}: id должен быть положительным")
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            parsed = int(value.strip())
        except ValueError as exc:
            raise BadRequestError(f"Вопрос №{fallback}: некорректный id") from exc
        if parsed < 1:
            raise BadRequestError(f"Вопрос №{fallback}: id должен быть положительным")
        return parsed
    raise BadRequestError(f"Вопрос №{fallback}: некорректный id")


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()
