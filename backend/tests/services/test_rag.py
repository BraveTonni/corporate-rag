"""Tests for grounded answer generation in ``RagService``."""

from collections.abc import Sequence

import pytest

from app.core.exceptions import (
    GatewayTimeoutError,
    ServiceUnavailableError,
    UpstreamServiceError,
)
from app.integrations.llm import LLMError, LLMNotConfiguredError, LLMTimeoutError
from app.services.rag import (
    INSUFFICIENT_ANSWER,
    MAX_CONTEXT_CHARS,
    NO_CONTEXT_ANSWER,
    RagService,
    _build_context,
    _is_insufficient,
)
from app.services.retrieval import RetrievedFragment
from tests.support import FakeLLM, StreamingLLM, build_chunk


def _fragment(
    chunk_id: int,
    content: str,
    document_id: int = 1,
    score: float = 0.5,
) -> RetrievedFragment:
    """Wrap a chunk into a retrieved fragment."""
    return RetrievedFragment(
        chunk=build_chunk(chunk_id, document_id, content),
        score=score,
    )


class FakeRetrieval:
    """Retrieval double returning a fixed fragment list."""

    def __init__(self, fragments: Sequence[RetrievedFragment]) -> None:
        self.fragments = list(fragments)
        self.calls: list[tuple[str, str, int | None, list[int] | None]] = []

    async def search(
        self,
        enterprise_id: str,
        query: str,
        top_k: int | None = None,
        document_ids: list[int] | None = None,
    ) -> list[RetrievedFragment]:
        self.calls.append((enterprise_id, query, top_k, document_ids))
        return self.fragments


def _service(llm: object, fragments: Sequence[RetrievedFragment]) -> RagService:
    return RagService(retrieval=FakeRetrieval(fragments), llm=llm, model="test-model")  # type: ignore[arg-type]


async def test_no_context_returns_refusal_without_calling_llm() -> None:
    # Arrange
    service = _service(FakeLLM("не должен вызываться"), [])

    # Act
    answer = await service.ask("acme", "Что написано в документе?")

    # Assert
    assert answer.answer == NO_CONTEXT_ANSWER
    assert answer.insufficient is True
    assert answer.model is None
    assert answer.documents_used == 0
    assert answer.retrieved_chunks == 0
    assert answer.sources == []


async def test_unconfigured_llm_raises_service_unavailable() -> None:
    # Arrange

    class UnconfiguredLLM:
        is_configured = False

        async def complete(self, system_prompt: str, user_prompt: str) -> str:
            raise AssertionError("must not be called")

    service = _service(UnconfiguredLLM(), [_fragment(1, "монтаж оборудования")])

    # Act
    with pytest.raises(ServiceUnavailableError, match="LLM is not configured"):
        await service.ask("acme", "монтаж")

    # Assert
    # The retrieval result exists, but a missing LLM must fail safely.


async def test_llm_not_configured_during_call_maps_to_service_unavailable() -> None:
    # Arrange
    class RaisingLLM:
        is_configured = True

        async def complete(self, system_prompt: str, user_prompt: str) -> str:
            raise LLMNotConfiguredError("not configured")

    service = _service(RaisingLLM(), [_fragment(1, "монтаж оборудования")])

    # Act
    with pytest.raises(ServiceUnavailableError):
        await service.ask("acme", "монтаж")

    # Assert
    # The integration error must be translated into a structured 503.


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (LLMTimeoutError("timeout"), GatewayTimeoutError),
        (LLMError("upstream failed"), UpstreamServiceError),
    ],
)
async def test_llm_errors_are_mapped(
    error: Exception,
    expected: type[Exception],
) -> None:
    # Arrange
    class RaisingLLM:
        is_configured = True

        async def complete(self, system_prompt: str, user_prompt: str) -> str:
            raise error

    service = _service(RaisingLLM(), [_fragment(1, "монтаж оборудования")])

    # Act
    with pytest.raises(expected):
        await service.ask("acme", "монтаж")

    # Assert
    # The specific LLM failure must keep its public status semantics.


@pytest.mark.parametrize(
    "answer",
    ["НЕДОСТАТОЧНО_ИНФОРМАЦИИ", "  недостаточно_информации  ", "INSUFFICIENT_INFORMATION"],
)
async def test_insufficient_marker_returns_refusal(answer: str) -> None:
    # Arrange
    service = _service(FakeLLM(answer), [_fragment(1, "монтаж оборудования")])

    # Act
    result = await service.ask("acme", "монтаж")

    # Assert
    assert result.answer == INSUFFICIENT_ANSWER
    assert result.insufficient is True
    assert result.sources == []
    assert result.retrieved_chunks == 1


async def test_answer_lists_multiple_sources_with_metadata() -> None:
    # Arrange
    fragments = [
        _fragment(1, "Первый фрагмент", document_id=1, score=0.9),
        _fragment(2, "Второй фрагмент", document_id=2, score=0.4),
    ]
    service = _service(FakeLLM("Ответ [1][2]."), fragments)

    # Act
    result = await service.ask("acme", "вопрос", top_k=3, document_ids=[1, 2])

    # Assert
    assert result.answer == "Ответ [1][2]."
    assert result.insufficient is False
    assert result.documents_used == 2
    assert result.retrieved_chunks == 2
    assert [source.chunk_index for source in result.sources] == [0, 0]
    assert result.sources[0].score == 0.9


async def test_context_is_truncated_at_the_character_budget() -> None:
    # Arrange
    large_fragments = [
        _fragment(index, "слово " * 400, document_id=index) for index in range(1, 10)
    ]
    service = _service(FakeLLM("Ответ."), large_fragments)

    # Act
    result = await service.ask("acme", "вопрос")

    # Assert
    assert len(result.sources) < len(large_fragments)
    context, included = _build_context(large_fragments)
    assert len(context) <= MAX_CONTEXT_CHARS + 2_500
    assert len(included) == len(result.sources)


def test_build_context_uses_placeholder_for_missing_document() -> None:
    # Arrange
    fragment = RetrievedFragment(
        chunk=build_chunk(1, 1, "Текст", with_document=False),
        score=0.1,
    )

    # Act
    context, included = _build_context([fragment])

    # Assert
    assert included == [fragment]
    assert "Без названия" in context


def test_build_context_renders_missing_page_and_section_as_dash() -> None:
    # Arrange
    fragment = RetrievedFragment(
        chunk=build_chunk(1, 1, "Текст", page=None, section=None),
        score=0.1,
    )

    # Act
    context, _ = _build_context([fragment])

    # Assert
    assert "страница: —" in context
    assert "раздел: —" in context


def test_is_insufficient_ignores_normal_answers() -> None:
    # Arrange
    answer = "Полный ответ на основе фрагментов [1]."

    # Act
    result = _is_insufficient(answer)

    # Assert
    assert result is False


async def test_stream_without_context_refuses_without_llm() -> None:
    # Arrange
    service = _service(FakeLLM("не должен вызываться"), [])

    # Act
    events = [event async for event in service.stream("group", "Что написано?")]

    # Assert
    assert [name for name, _ in events] == ["phase", "sources", "phase", "token", "done"]
    assert events[1][1] == {"sources": []}
    assert events[3][1] == {"delta": NO_CONTEXT_ANSWER}
    assert events[4][1]["insufficient"] is True
    assert events[4][1]["documents_used"] == 0


async def test_stream_emits_sources_tokens_and_done() -> None:
    # Arrange
    fragments = [
        _fragment(1, "монтаж оборудования", document_id=1, score=0.9),
        _fragment(2, "настройка оборудования", document_id=2, score=0.4),
    ]
    llm = StreamingLLM(
        ["Монтаж оборудования ", "описан в [1] ", "и настройка в [2]."]
    )
    service = _service(llm, fragments)

    # Act
    events = [event async for event in service.stream("group", "монтаж и настройка")]

    # Assert
    names = [name for name, _ in events]
    assert names[0] == "phase"
    assert events[1][1] == {"phase": "reranking"}
    assert names[2] == "sources"
    assert events[2][1]["sources"][0]["enterprise_id"] == "acme"
    assert names[3] == "phase"
    tokens = [data["delta"] for name, data in events if name == "token"]
    expected = "Монтаж оборудования описан в [1] и настройка в [2]."
    assert "".join(str(token) for token in tokens) == expected
    assert names[-1] == "done"
    assert events[-1][1]["insufficient"] is False
    assert events[-1][1]["documents_used"] == 2
    assert len(llm.calls) == 1


@pytest.mark.parametrize(
    "marker",
    ["НЕДОСТАТОЧНО_ИНФОРМАЦИИ", "  НЕДОСТАТОЧНО_ИНФОРМАЦИИ  ", "INSUFFICIENT_INFORMATION"],
)
async def test_stream_replaces_insufficient_marker_with_refusal(marker: str) -> None:
    # Arrange
    service = _service(StreamingLLM([marker]), [_fragment(1, "монтаж оборудования")])

    # Act
    events = [event async for event in service.stream("acme", "монтаж")]

    # Assert
    sources_events = [data for name, data in events if name == "sources"]
    assert sources_events[-1] == {"sources": []}
    tokens = [str(data["delta"]) for name, data in events if name == "token"]
    assert tokens == [INSUFFICIENT_ANSWER]
    assert events[-1][1]["insufficient"] is True


async def test_stream_rejects_unconfigured_llm() -> None:
    # Arrange
    class UnconfiguredLLM:
        is_configured = False

        async def complete(self, system_prompt: str, user_prompt: str) -> str:
            raise AssertionError("must not be called")

        async def stream(self, system_prompt: str, user_prompt: str) -> object:
            raise AssertionError("must not be called")

    service = _service(UnconfiguredLLM(), [_fragment(1, "монтаж")])

    # Act
    events: list[tuple[str, dict[str, object]]] = []
    with pytest.raises(ServiceUnavailableError):
        async for event in service.stream("acme", "монтаж"):
            events.append(event)

    # Assert
    assert events[0][0] == "phase"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (LLMTimeoutError("timeout"), GatewayTimeoutError),
        (LLMNotConfiguredError("missing"), ServiceUnavailableError),
        (LLMError("upstream failed"), UpstreamServiceError),
    ],
)
async def test_stream_maps_llm_errors(error: Exception, expected: type[Exception]) -> None:
    # Arrange
    service = _service(
        StreamingLLM(["часть ответа"], error=error),
        [_fragment(1, "монтаж")],
    )

    # Act
    with pytest.raises(expected):
        async for _event in service.stream("acme", "монтаж"):
            pass

    # Assert
    # The streaming path must preserve the same public status semantics as /ask.
