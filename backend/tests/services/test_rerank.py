"""Tests for the reranking stages and their factory."""

import pytest

from app.integrations.llm import LLMError
from app.models.knowledge import KnowledgeChunk
from app.services.rerank import (
    HeuristicReranker,
    LLMReranker,
    NoopReranker,
    build_reranker,
)
from app.services.retrieval import RetrievedFragment


def _fragment(chunk_id: int, content: str, score: float = 1.0) -> RetrievedFragment:
    chunk = KnowledgeChunk(
        id=chunk_id,
        enterprise_id="acme",
        document_id=1,
        chunk_index=chunk_id,
        page=1,
        section="Раздел",
        content=content,
    )
    return RetrievedFragment(chunk=chunk, score=score)


class FakeLLM:
    """LLM double returning a canned reply or raising."""

    def __init__(self, reply: str | Exception) -> None:
        self.reply = reply
        self.prompts: list[str] = []
        self.configured = True

    @property
    def is_configured(self) -> bool:
        return self.configured

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.prompts.append(user_prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


async def test_noop_reranker_keeps_order() -> None:
    # Arrange
    fragments = [_fragment(1, "a"), _fragment(2, "b")]

    # Act
    result = await NoopReranker().rerank("query", fragments)

    # Assert
    assert [fragment.chunk.id for fragment in result] == [1, 2]


async def test_heuristic_reranker_boosts_term_coverage_and_phrase_match() -> None:
    # Arrange
    fragments = [
        _fragment(1, "Совсем не про то содержимое фрагмента", score=1.0),
        _fragment(2, "Монтаж оборудования выполняется по инструкции", score=1.0),
    ]
    reranker = HeuristicReranker()

    # Act
    result = await reranker.rerank("Монтаж оборудования", fragments)

    # Assert: the matching fragment jumps to the top with coverage + phrase bonuses.
    assert [fragment.chunk.id for fragment in result] == [2, 1]
    assert result[0].score == pytest.approx(1.0 + 0.5 + 0.3)
    assert result[1].score == pytest.approx(1.0)


async def test_heuristic_reranker_adds_phrase_bonus_for_exact_match() -> None:
    # Arrange
    fragments = [
        _fragment(1, "монтаж и обслуживание оборудования на объекте", score=1.0),
        _fragment(2, "Раздел про прочее: монтаж оборудования", score=1.0),
    ]
    reranker = HeuristicReranker()

    # Act
    result = await reranker.rerank("монтаж оборудования", fragments)

    # Assert: chunk 1 has full term coverage but no exact phrase; chunk 2 has both.
    assert [fragment.chunk.id for fragment in result] == [2, 1]
    assert result[0].score == pytest.approx(1.0 + 0.5 + 0.3)
    assert result[1].score == pytest.approx(1.0 + 0.5)


async def test_heuristic_reranker_keeps_order_without_matching_terms() -> None:
    # Arrange
    reranker = HeuristicReranker()

    # Act
    result = await reranker.rerank("   ", [_fragment(1, "a"), _fragment(2, "b")])

    # Assert
    assert [fragment.chunk.id for fragment in result] == [1, 2]


async def test_llm_reranker_applies_parsed_scores() -> None:
    # Arrange
    llm = FakeLLM("1: 10\n2: 0\nневерно оформленная строка\n3: 12\n")
    reranker = LLMReranker(llm)
    fragments = [_fragment(1, "alpha", score=0.5), _fragment(2, "beta", score=0.5)]

    # Act
    result = await reranker.rerank("вопрос", fragments)

    # Assert: passage 1 gets +1.0, passage 2 gets 0.0 (bonus clamped to 0..1).
    assert [fragment.chunk.id for fragment in result] == [1, 2]
    assert result[0].score == pytest.approx(1.5)
    assert result[1].score == pytest.approx(0.5)
    assert "[1] alpha" in llm.prompts[0]


async def test_llm_reranker_single_fragment_skips_llm_call() -> None:
    # Arrange
    llm = FakeLLM("1: 10")

    # Act
    result = await LLMReranker(llm).rerank("вопрос", [_fragment(1, "alpha")])

    # Assert
    assert llm.prompts == []
    assert [fragment.chunk.id for fragment in result] == [1]


async def test_llm_reranker_degrades_to_fused_order_on_llm_error() -> None:
    # Arrange
    llm = FakeLLM(LLMError("boom"))
    fragments = [_fragment(1, "alpha"), _fragment(2, "beta")]

    # Act
    result = await LLMReranker(llm).rerank("вопрос", fragments)

    # Assert
    assert [fragment.chunk.id for fragment in result] == [1, 2]


def test_build_reranker_modes() -> None:
    # Arrange
    from app.core.config import Settings

    def settings(mode: str) -> object:
        return Settings(_env_file=None, rag_reranker=mode)  # type: ignore[arg-type]

    # Act / Assert
    assert isinstance(build_reranker(settings("none"), FakeLLM("")), NoopReranker)  # type: ignore[arg-type]
    assert isinstance(build_reranker(settings("heuristic"), FakeLLM("")), HeuristicReranker)  # type: ignore[arg-type]
    assert isinstance(
        build_reranker(settings("llm"), FakeLLM("1: 5")),  # type: ignore[arg-type]
        LLMReranker,
    )


def test_build_reranker_degrades_llm_mode_without_configured_model() -> None:
    # Arrange
    from app.core.config import Settings

    unconfigured = FakeLLM("")
    unconfigured.configured = False

    # Act
    reranker = build_reranker(Settings(_env_file=None, rag_reranker="llm"), unconfigured)  # type: ignore[arg-type]

    # Assert
    assert isinstance(reranker, HeuristicReranker)
