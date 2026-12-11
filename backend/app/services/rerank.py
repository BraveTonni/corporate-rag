"""Second-stage reranking of retrieved fragments.

The reranker receives the fused hybrid candidate pool and re-orders it by
relevance to the query before the final diversity/top-k cut. Three modes:

- ``none``      — identity, keeps the fused order.
- ``heuristic`` — deterministic lexical boosts: query-term coverage and an
  exact-phrase bonus. Fast, offline, fully predictable.
- ``llm``       — asks the configured chat model to grade each passage
  0..10; any failure degrades to the fused order with a warning.
"""

import logging
import re

from app.core.config import Settings
from app.integrations.llm import LLMClient, LLMError
from app.knowledge.search import tokenize
from app.services.retrieval import Reranker, RetrievedFragment

logger = logging.getLogger(__name__)

_SCORE_LINE_RE = re.compile(r"^\s*(\d+)\s*[:\-—]\s*([0-9]+(?:\.[0-9]+)?)\s*$")
_SNIPPET_CHARS = 400


class NoopReranker:
    """Keeps the incoming fused order untouched."""

    async def rerank(
        self, query: str, fragments: list[RetrievedFragment]
    ) -> list[RetrievedFragment]:
        """Return the fragments unchanged."""
        return list(fragments)


class HeuristicReranker:
    """Deterministic lexical reranking on top of the fused scores.

    Adds a normalized query-term coverage bonus and an exact-phrase bonus to
    the fused score; ties keep the fused order (stable sort).
    """

    def __init__(self, coverage_weight: float = 0.5, phrase_bonus: float = 0.3) -> None:
        self._coverage_weight = coverage_weight
        self._phrase_bonus = phrase_bonus

    async def rerank(
        self, query: str, fragments: list[RetrievedFragment]
    ) -> list[RetrievedFragment]:
        """Re-score fragments with term coverage and phrase-match bonuses."""
        query_tokens = set(tokenize(query))
        if not query_tokens:
            return list(fragments)
        needle = query.strip().lower()
        scored: list[RetrievedFragment] = []
        for fragment in fragments:
            content_tokens = set(tokenize(fragment.chunk.content))
            coverage = len(query_tokens & content_tokens) / len(query_tokens)
            bonus = self._phrase_bonus if needle in fragment.chunk.content.lower() else 0.0
            scored.append(
                RetrievedFragment(
                    chunk=fragment.chunk,
                    score=fragment.score + self._coverage_weight * coverage + bonus,
                )
            )
        scored.sort(key=lambda fragment: fragment.score, reverse=True)
        return scored


class LLMReranker:
    """Grades passages with the configured chat model.

    The model returns one ``index: score`` line per passage; scores are
    normalized to ``0..1`` and added to the fused score so unrated passages
    keep their original relative order. Any LLM failure degrades to the
    fused order instead of breaking the answer.
    """

    def __init__(self, llm: LLMClient, snippet_chars: int = _SNIPPET_CHARS) -> None:
        self._llm = llm
        self._snippet_chars = snippet_chars

    async def rerank(
        self, query: str, fragments: list[RetrievedFragment]
    ) -> list[RetrievedFragment]:
        """Re-order fragments using model-graded relevance scores."""
        if len(fragments) <= 1:
            return list(fragments)
        try:
            response = await self._llm.complete(
                "You are a search relevance judge. Rate how well each numbered "
                "passage answers the query.",
                self._build_prompt(query, fragments),
            )
        except LLMError as exc:
            logger.warning("LLM reranking failed, keeping fused order: %s", exc)
            return list(fragments)
        bonuses = self._parse_scores(response, len(fragments))
        scored: list[RetrievedFragment] = []
        for index, fragment in enumerate(fragments):
            scored.append(
                RetrievedFragment(
                    chunk=fragment.chunk,
                    score=fragment.score + bonuses.get(index, 0.0),
                )
            )
        scored.sort(key=lambda fragment: fragment.score, reverse=True)
        return scored

    def _build_prompt(self, query: str, fragments: list[RetrievedFragment]) -> str:
        passages = "\n".join(
            f"[{position}] {fragment.chunk.content[: self._snippet_chars]}"
            for position, fragment in enumerate(fragments, start=1)
        )
        return (
            f"Query: {query}\n\nPassages:\n{passages}\n\n"
            "Answer with exactly one line per passage in the format "
            "`index: score`, where score is relevance from 0 to 10."
        )

    def _parse_scores(self, response: str, count: int) -> dict[int, float]:
        """Extract per-passage bonuses; malformed or out-of-range lines are ignored."""
        bonuses: dict[int, float] = {}
        for line in response.splitlines():
            match = _SCORE_LINE_RE.match(line)
            if not match:
                continue
            index = int(match.group(1))
            raw = float(match.group(2))
            if not 1 <= index <= count:
                continue
            bonuses[index - 1] = max(0.0, min(10.0, raw)) / 10.0
        return bonuses


def build_reranker(config: Settings, llm: LLMClient) -> Reranker:
    """Return the reranking stage selected by ``RAG_RERANKER``.

    ``llm`` silently degrades to heuristic reranking when the chat model is
    not configured, so the retrieval pipeline always has a working stage.
    """
    mode = config.rag_reranker
    if mode == "none":
        return NoopReranker()
    if mode == "llm" and llm.is_configured:
        return LLMReranker(llm)
    if mode == "llm":
        logger.warning("RAG_RERANKER=llm but the LLM is not configured; using heuristic reranking")
    return HeuristicReranker()
