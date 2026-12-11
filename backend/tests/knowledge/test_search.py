"""Lexical BM25 search over knowledge chunk contents."""

from app.knowledge.search import BM25Index, SearchHit, tokenize


def test_tokenize_normalizes_russian_morphology_and_drops_noise() -> None:
    # Arrange
    text = "Документы и в на документ 5"

    # Act
    tokens = tokenize(text)

    # Assert
    assert tokenize("документ") == tokenize("документы") == tokenize("ДОКУМЕНТЫ")
    assert len(tokenize("документы")) == 1
    assert tokens == ["документ", "документ"]


def test_search_ranks_documents_by_relevance() -> None:
    # Arrange
    index = BM25Index(
        [
            "Инструкция по технике безопасности. Безопасность превыше всего.",
            "Регламент безопасности при обслуживании оборудования.",
            "Кулинарный рецепт борща со сметаной.",
        ]
    )

    # Act
    hits = index.search("безопасность")

    # Assert
    assert [hit.index for hit in hits] == [0, 1]
    assert all(isinstance(hit, SearchHit) for hit in hits)
    assert all(hit.score > 0 for hit in hits)
    assert hits[0].score > hits[1].score
    assert hits[0] == SearchHit(index=0, score=hits[0].score)


def test_search_matches_english_words_with_stemming() -> None:
    # Arrange
    index = BM25Index(
        [
            "The quick brown fox jumps over the lazy dog.",
            "Python asyncio tutorial for beginners.",
        ]
    )
    queries = ("jumping fox", "tutorials")

    # Act
    hits = {query: index.search(query) for query in queries}

    # Assert
    assert [hit.index for hit in hits["jumping fox"]] == [0]
    assert [hit.index for hit in hits["tutorials"]] == [1]
    assert hits["tutorials"] == index.search("tutorial")


def test_search_returns_empty_for_blank_or_stopword_only_queries() -> None:
    # Arrange
    index = BM25Index(
        [
            "Инструкция по технике безопасности.",
            "Регламент обслуживания оборудования.",
        ]
    )
    queries = ["", "   \t\n ", "и в на the and of", "!!! ??? 5"]

    # Act
    results = [index.search(query) for query in queries]

    # Assert
    assert results[0] == []
    assert results[1] == []
    assert results[2] == []
    assert results[3] == []


def test_search_returns_empty_for_empty_corpus_or_tokenless_documents() -> None:
    # Arrange
    empty_index = BM25Index([])
    tokenless_index = BM25Index(["", "!!! ???", "и в на"])

    # Act
    results = [
        empty_index.search("документ"),
        tokenless_index.search("документ"),
        tokenless_index.search(""),
    ]

    # Assert
    assert results[0] == []
    assert results[1] == []
    assert results[2] == []


def test_search_breaks_score_ties_by_document_index() -> None:
    # Arrange
    contents = [
        "Документ о правилах.",
        "Документ о правилах.",
        "Документ о правилах.",
    ]
    index = BM25Index(contents)

    # Act
    hits = index.search("документ")

    # Assert
    assert [hit.index for hit in hits] == [0, 1, 2]
    assert len({hit.score for hit in hits}) == 1
    # A term present in every document still has a non-negative IDF.
    assert hits[0].score > 0


def test_search_respects_limit_after_ranking() -> None:
    # Arrange
    index = BM25Index(
        [
            "документ документ документ о правилах",
            "документ документ о правилах",
            "документ о правилах",
        ]
    )
    ranked = index.search("документ")
    limits = (None, 2, 10, 0)

    # Act
    limited = [index.search("документ", limit=limit) for limit in limits]

    # Assert
    assert [hit.index for hit in ranked] == [0, 1, 2]
    assert limited[0] == ranked
    assert limited[1] == ranked[:2]
    assert limited[2] == ranked
    assert limited[3] == []


def test_search_handles_mixed_russian_english_text() -> None:
    # Arrange
    index = BM25Index(
        [
            "Настройка Docker контейнера на сервере",
            "Установка Python пакетов в виртуальное окружение",
            "Договор аренды помещения",
        ]
    )
    queries = ("Docker Python", "docker контейнер", "python установка", "аренда")

    # Act
    results = {query: index.search(query) for query in queries}

    # Assert
    assert tokenize("Docker и Python") == ["docker", "python"]
    assert {hit.index for hit in results["Docker Python"]} == {0, 1}
    assert [hit.index for hit in results["docker контейнер"]] == [0]
    assert [hit.index for hit in results["python установка"]] == [1]
    assert [hit.index for hit in results["аренда"]] == [2]
