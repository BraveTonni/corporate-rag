"""Pure lexical BM25 search over knowledge chunk contents.

The module has no I/O, no settings and no database dependencies: it maps already
loaded chunk texts to ranked hits and is meant to be the retrieval stage of RAG.
"""

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, cast

import snowballstemmer

# Unicode words: letters (Cyrillic, Latin, ...) and digits, but not underscores.
_WORD_RE = re.compile(r"[^\W_]+")
_CYRILLIC_RE = re.compile(r"[а-я]")


class _Stemmer(Protocol):
    def stemWord(self, word: str) -> str: ...


_RU_STEMMER = cast(
    _Stemmer,
    snowballstemmer.stemmer("russian"),  # pyright: ignore[reportUnknownMemberType]
)
_EN_STEMMER = cast(
    _Stemmer,
    snowballstemmer.stemmer("english"),  # pyright: ignore[reportUnknownMemberType]
)

_RU_STOP_WORDS = frozenset(
    """
    а без более больше будто бы был была были было быть в вам вас вдруг ведь во вот
    впрочем все всего всех всю вы где да даже до его ее её ей ему если есть еще ещё ж
    же за зачем здесь и из или им их к как какая какой когда кто куда ли лишь между
    меня мне много мой моя мы на над надо наконец нас не него нее неё ней нельзя нет ни
    нибудь никогда ним них ничего но ну о об оба один он она они оно от очень перед по
    под после потом потому почему при про раз разве с сам сама сами само свое своё свои
    своим своих свой свою себе себя сейчас со совсем так также такой там тебя тем теперь
    то того тоже той только том тот тут ты у уж уже чего чей чем через что чтоб чтобы
    чуть эта эти это этого этой этом этот эту я
    """.split()
)

_EN_STOP_WORDS = frozenset(
    """
    a about above after again against all also am an and any are as at be because been
    before being below between both but by can could did do does doing down during each
    few for from further had has have having he her here hers herself him himself his how
    i if in into is it its itself just me more most my myself no nor not of off on once
    only or other our ours ourselves out over own same she should so some such than that
    the their theirs them themselves then there these they this those through to too
    under until up very was we were what when where which while who whom why will with
    would you your yours yourself yourselves
    """.split()
)

_STOP_WORDS = _RU_STOP_WORDS | _EN_STOP_WORDS


def _stem(token: str) -> str:
    """Stem a lowercase token with the Snowball stemmer of its script."""
    if _CYRILLIC_RE.search(token):
        return _RU_STEMMER.stemWord(token)
    return _EN_STEMMER.stemWord(token)


def tokenize(text: str) -> list[str]:
    """Split text into normalized search terms.

    Tokens are Unicode lowercase words (Cyrillic/Latin/digits); single-character
    tokens and Russian/English stop words are dropped, and the rest is stemmed
    with the Snowball stemmer for its language. Mixed-language text is supported.
    """
    if not text:
        return []
    normalized = text.lower().replace("ё", "е")
    tokens: list[str] = []
    for word in _WORD_RE.findall(normalized):
        if len(word) < 2 or word in _STOP_WORDS:
            continue
        tokens.append(_stem(word))
    return tokens


@dataclass(frozen=True)
class SearchHit:
    """A ranked chunk: its position in the indexed sequence and BM25 score."""

    index: int
    score: float


class BM25Index:
    """In-memory BM25 index over pre-loaded chunk contents.

    Document tokens, term frequencies and lengths are prepared once in the
    constructor, so ``search`` only touches query terms.
    """

    def __init__(self, contents: Sequence[str], k1: float = 1.5, b: float = 0.75) -> None:
        if k1 < 0:
            raise ValueError("k1 must be non-negative")
        if not 0.0 <= b <= 1.0:
            raise ValueError("b must be between 0 and 1")

        self._k1 = k1
        self._b = b
        self._doc_count = len(contents)
        self._term_freqs: list[Counter[str]] = []
        self._doc_lengths: list[int] = []
        postings: dict[str, list[int]] = {}

        for index, content in enumerate(contents):
            frequencies = Counter(tokenize(content))
            self._term_freqs.append(frequencies)
            self._doc_lengths.append(sum(frequencies.values()))
            for term in frequencies:
                postings.setdefault(term, []).append(index)

        self._postings = postings
        total_length = sum(self._doc_lengths)
        self._avg_doc_length = total_length / self._doc_count if self._doc_count else 0.0

    def _idf(self, document_frequency: int) -> float:
        """Non-negative BM25 inverse document frequency."""
        return math.log(
            1.0 + (self._doc_count - document_frequency + 0.5) / (document_frequency + 0.5)
        )

    def search(self, query: str, limit: int | None = None) -> list[SearchHit]:
        """Rank chunks by BM25 relevance to the query.

        Only chunks with a positive score are returned, ordered by descending
        score with the chunk index as a stable tie-break. ``limit`` is applied
        after ranking; a non-positive limit yields no hits.
        """
        if limit is not None and limit <= 0:
            return []
        query_terms = set(tokenize(query))
        if not query_terms or self._doc_count == 0:
            return []

        scores: dict[int, float] = {}
        for term in query_terms:
            postings = self._postings.get(term)
            if not postings:
                continue
            idf = self._idf(len(postings))
            for index in postings:
                frequency = self._term_freqs[index][term]
                length_ratio = self._doc_lengths[index] / self._avg_doc_length
                norm = self._k1 * (1.0 - self._b + self._b * length_ratio)
                contribution = idf * frequency * (self._k1 + 1.0) / (frequency + norm)
                scores[index] = scores.get(index, 0.0) + contribution

        hits = [
            SearchHit(index=index, score=score) for index, score in scores.items() if score > 0.0
        ]
        hits.sort(key=lambda hit: (-hit.score, hit.index))
        if limit is not None:
            hits = hits[:limit]
        return hits
