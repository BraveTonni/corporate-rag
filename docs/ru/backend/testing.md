[English](../../en/backend/testing.md) | Русский

# Тестирование и проверки качества

Backend проверяется `pytest`, `pyright` и `ruff`. Тесты изолированы: in-memory
SQLite, временный каталог `knowledge/`, подмена внешних клиентов. Реальная сеть
(MinerU, LLM, S3) в тестах не используется.

---

## 1. Инструменты

| Инструмент | Конфигурация |
| --- | --- |
| `pytest` | `pyproject.toml`: `testpaths = ["tests"]`, `pythonpath = ["."]`, `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "function"`, `addopts = "-q"` |
| `pytest-asyncio` | async-тесты без явных маркеров в большинстве файлов |
| `pytest-cov` | dev-зависимость; `[tool.coverage]` в `pyproject.toml`, `core = "sysmon"`, порог 100%, CI-гейт `--cov-fail-under=100` |
| `httpx` | `AsyncClient` + `ASGITransport(app=app)` — запросы к приложению без сети |
| `pyright` | `include = ["app"]`, `typeCheckingMode = "strict"`, Python 3.13 |
| `ruff` | line-length 100, правила `E`, `W`, `F`, `I`, `B`, `UP`, `E501`; `ruff format` |

Зависимости dev-группы: `pyright`, `pytest`, `pytest-asyncio`, `pytest-cov`,
`ruff`.

---

## 2. Запуск

```powershell
cd backend
uv sync
uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=100
uv run pyright
uv run ruff check .
uv run ruff format --check .
```

В CI (`.github/workflows/backend-ci.yml`) те же команды выполняются в job
`quality` после `uv sync --frozen`; coverage-гейт — **100%**.

---

## 3. Фикстуры и изоляция

`backend/tests/conftest.py`:

- `session_factory` — новый async engine `sqlite+aiosqlite://` на каждый тест,
  `StaticPool`, `create_all` по метаданным, dispose после теста;
- `client` — подменяет `app.dependency_overrides[get_session]` на сессию из
  фабрики и отдаёт `httpx.AsyncClient` через `ASGITransport`;
- после теста `dependency_overrides.clear()` (в `test_knowledge_api.py` есть
  autouse-фикстура `cleanup_client`).

Дополнительно в тестах:

- `storage` — `KnowledgeStorage(tmp_path / "knowledge")`, не трогает реальный
  `backend/knowledge/`;
- фейки и хелперы в `tests/support.py`: `FakeLLM`, `FailingLLM`, `TimeoutLLM`,
  `UpstreamErrorLLM`, `NotConfiguredLLM`, `FakeS3`, `FakeMinerU`, `make_archive`,
  `build_chunk`, `add_document_with_chunks`;
- `monkeypatch` подменяет фоновую задачу и лимит загрузки.

Реальный `backend/knowledge/external` и `backend/knowledge/processed` тестами не
изменяются.

---

## 4. Стиль AAA

Каждый тест пишется по принципу **Arrange → Act → Assert**; в теле явно
разделяются блоки комментариями, если тест длиннее нескольких строк.

Пример из `tests/api/test_health.py`:

```python
async def test_health(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.
    # Act
    response = await client.get("/health")

    # Assert
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
```

Правила:

- подготовка — в фикстуры/хелперы;
- в Act — одно целевое действие (HTTP-запрос или вызов сервиса);
- в Assert — результат и побочные эффекты;
- не смешивать подготовку и действие.

---

## 5. Что покрыто

На ветке `main` — **299 тестов** (298 passed, 1 platform-skip на Windows:
symlink-сценарий), **100% строк `app/`** (`1670 stmts`, `0 miss`). Тесты
разложены по слоям:

| Каталог | Что проверяет |
| --- | --- |
| `tests/api/` | health, JSON-контракт, knowledge upload/list/get/delete/sync/process/search/ask, 201/202/204/400/404/409/413/422/502/503, deps |
| `tests/services/` | upload/sync/S3-fallback/delete, ingestion success/failure/restore, jobs, RAG (no-context/unconfigured/timeout/upstream/insufficient/truncation), retrieval (filters/caps/score) |
| `tests/repositories/` | все фильтры, пагинация, replace/delete/count, пустые `document_ids` |
| `tests/integrations/` | LLM (payload, timeout, HTTP/malformed JSON), MinerU (create/upload/poll/download, sanitization, errors), S3 (bucket, pagination, boto errors) |
| `tests/knowledge/` | parser (structured/content_list/markdown fallback), chunking, BM25 search, storage (path traversal, ZIP limits, symlink, cleanup) |
| `tests/core/` | config validators/cache, logging, exceptions |
| `tests/system/` | lifespan с S3 и без, init_db, session/dispose, create_app |

Проверяемые инварианты:

- изоляция предприятий в API и retrieval;
- отказ без контекста **без вызова LLM**;
- несколько документов в ответе (`documents_used`, `sources`);
- `404`, `409`, `413`, `422`, `502`, `503`, `504`;
- path traversal и symlink в ZIP;
- безопасные сообщения об ошибках без утечки URL/ключей;
- стабильность контракта `/health` и `/`;
- 100% строк `app/` под coverage-гейтом.

---

## 6. Что не покрыто

| Область | Комментарий |
| --- | --- |
| Реальные MinerU, DeepSeek, SeaweedFS | в тестах только фейки/`MockTransport`; контракт провайдеров проверен по мокам, не по живым сервисам |
| PostgreSQL | тесты на SQLite; PostgreSQL-специфичные типы/поведение не проверяются |
| Фоновая обработка в реальном процессе | `BackgroundTasks` подменяется; рестарт/зависание `processing` не тестируется |
| Конкурентность и гонки | нет нагрузочных и многопоточных тестов |
| Аутентификация/авторизация | отсутствует в коде |
| Frontend | отдельного набора тестов нет; см. [../frontend/README.md](../frontend/README.md) |
| Линт/типы frontend | проверки frontend — в отдельном CI workflow |

---

## 7. Pyright и Ruff

- **Pyright strict** только для `app`; тесты не входят в `include`.
- **Ruff** проверяет весь `backend` (`ruff check .`), включая тесты; формат —
  `ruff format --check .`.
- Новые ошибки типов и линта не допускаются: CI падает на любом ненулевом коде.

Типичные требования:

- полные type hints;
- импорты сортируются ruff (`I`);
- строки ≤ 100 символов (`E501`);
- без неиспользуемых переменных/импортов (`F`);
- `B` — bugbear-правила.

---

## 8. Как добавить тест

1. Выберите уровень: чистую функцию (`knowledge/*`) — unit-тест без БД; API —
   через `client`; сервис — с `session_factory` и фейками.
2. Подготовьте данные в Arrange: документ/чанки через `add_document_with_chunks`
   или модель напрямую.
3. Сделайте одно действие в Act.
4. Проверьте HTTP-код/JSON/побочные эффекты в Assert.
5. Для внешних сервисов используйте фейк или `httpx.MockTransport`; реальную
   сеть не трогайте.
6. Убедитесь, что `pytest`, `pyright`, `ruff check`,
   `ruff format --check` проходят.

---

## 9. Требует уточнения

- `pyright` не проверяет `tests/`, поэтому типы в тестах контролируются только
  pytest/ruff.
- Тесты не проверяют поведение на PostgreSQL, который используется в Docker.
- Нет тестов на фронтенд и на сквозной сценарий «frontend → backend».

---

## Связанные документы

- [README.md](README.md)
- [api-contract.md](api-contract.md)
- [rag.md](rag.md)
- [../ci-cd.md](../ci-cd.md)
