English | [Русский](../../ru/backend/testing.md)

# Testing and quality checks

The backend is checked by `pytest`, `pyright` and `ruff`. Tests are isolated:
in-memory SQLite, a temporary `knowledge/` directory, replaced external
clients. Real network (MinerU, LLM, S3) is never used in tests.

---

## 1. Tools

| Tool | Configuration |
| --- | --- |
| `pytest` | `pyproject.toml`: `testpaths = ["tests"]`, `pythonpath = ["."]`, `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "function"`, `addopts = "-q"` |
| `pytest-asyncio` | async tests without explicit markers in most files |
| `pytest-cov` | dev dependency; `[tool.coverage]` in `pyproject.toml`, `core = "sysmon"`, threshold 100%, CI gate `--cov-fail-under=100` |
| `httpx` | `AsyncClient` + `ASGITransport(app=app)` — requests to the application without network |
| `pyright` | `include = ["app"]`, `typeCheckingMode = "strict"`, Python 3.13 |
| `ruff` | line-length 100, rules `E`, `W`, `F`, `I`, `B`, `UP`, `E501`; `ruff format` |

Dev-group dependencies: `pyright`, `pytest`, `pytest-asyncio`, `pytest-cov`,
`ruff`.

---

## 2. Running

```powershell
cd backend
uv sync
uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=100
uv run pyright
uv run ruff check .
uv run ruff format --check .
```

In CI (`.github/workflows/backend-ci.yml`) the same commands run in the
`quality` job after `uv sync --frozen`; the coverage gate is **100%**.

---

## 3. Fixtures and isolation

`backend/tests/conftest.py`:

- `session_factory` — a new async engine `sqlite+aiosqlite://` per test,
  `StaticPool`, `create_all` over the metadata, dispose after the test;
- `client` — overrides `app.dependency_overrides[get_session]` with a session
  from the factory and serves `httpx.AsyncClient` via `ASGITransport`;
- after the test `dependency_overrides.clear()` (in `test_knowledge_api.py`
  there is an autouse fixture `cleanup_client`).

Additionally in tests:

- `storage` — `KnowledgeStorage(tmp_path / "knowledge")`, never touches the
  real `backend/knowledge/`;
- fakes and helpers in `tests/support.py`: `FakeLLM`, `FailingLLM`,
  `TimeoutLLM`, `UpstreamErrorLLM`, `NotConfiguredLLM`, `FakeS3`, `FakeMinerU`,
  `make_archive`, `build_chunk`, `add_document_with_chunks`;
- `monkeypatch` replaces the background task and the upload limit.

The real `backend/knowledge/external` and `backend/knowledge/processed` are not
modified by tests.

---

## 4. AAA style

Every test follows **Arrange → Act → Assert**; the body separates the blocks
with comments when the test is longer than a few lines.

Example from `tests/api/test_health.py`:

```python
async def test_health(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.
    # Act
    response = await client.get("/health")

    # Assert
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
```

Rules:

- preparation goes into fixtures/helpers;
- Act contains one target action (an HTTP request or a service call);
- Assert checks the result and side effects;
- do not mix preparation and action.

---

## 5. What is covered

On branch `main` — **299 tests** (298 passed, 1 platform-skip on Windows: a
symlink scenario), **100% of lines of `app/`** (`1670 stmts`, `0 miss`). Tests
are laid out by layer:

| Directory | What it checks |
| --- | --- |
| `tests/api/` | health, JSON contract, knowledge upload/list/get/delete/sync/process/search/ask, 201/202/204/400/404/409/413/422/502/503, deps |
| `tests/services/` | upload/sync/S3-fallback/delete, ingestion success/failure/restore, jobs, RAG (no-context/unconfigured/timeout/upstream/insufficient/truncation), retrieval (filters/caps/score) |
| `tests/repositories/` | all filters, pagination, replace/delete/count, empty `document_ids` |
| `tests/integrations/` | LLM (payload, timeout, HTTP/malformed JSON), MinerU (create/upload/poll/download, sanitization, errors), S3 (bucket, pagination, boto errors) |
| `tests/knowledge/` | parser (structured/content_list/markdown fallback), chunking, BM25 search, storage (path traversal, ZIP limits, symlink, cleanup) |
| `tests/core/` | config validators/cache, logging, exceptions |
| `tests/system/` | lifespan with and without S3, init_db, session/dispose, create_app |

Invariants checked:

- enterprise isolation in the API and retrieval;
- refusal without context **without an LLM call**;
- several documents in the answer (`documents_used`, `sources`);
- `404`, `409`, `413`, `422`, `502`, `503`, `504`;
- path traversal and symlinks in ZIP;
- safe error messages without URL/key leaks;
- stability of the `/health` and `/` contract;
- 100% of lines of `app/` under the coverage gate.

---

## 6. What is not covered

| Area | Comment |
| --- | --- |
| Real MinerU, DeepSeek, SeaweedFS | only fakes/`MockTransport` in tests; the provider contracts are verified against mocks, not live services |
| PostgreSQL | tests run on SQLite; PostgreSQL-specific types/behavior are not checked |
| Background processing in a real process | `BackgroundTasks` is replaced; restart/stuck `processing` is not tested |
| Concurrency and races | no load or multi-threaded tests |
| Authentication/authorization | absent in the code |
| Frontend | no separate test suite; see [../frontend/README.md](../frontend/README.md) |
| Frontend lint/types | frontend checks live in a separate CI workflow |

---

## 7. Pyright and Ruff

- **Pyright strict** only for `app`; tests are not in `include`.
- **Ruff** checks the whole `backend` (`ruff check .`), including tests; format
  — `ruff format --check .`.
- New type and lint errors are not allowed: CI fails on any non-zero code.

Typical requirements:

- full type hints;
- imports sorted by ruff (`I`);
- lines ≤ 100 chars (`E501`);
- no unused variables/imports (`F`);
- `B` — bugbear rules.

---

## 8. How to add a test

1. Pick the level: a pure function (`knowledge/*`) — a unit test without a DB;
   the API — via `client`; a service — with `session_factory` and fakes.
2. Prepare data in Arrange: document/chunks via `add_document_with_chunks` or
   the model directly.
3. Perform one action in Act.
4. Check the HTTP code/JSON/side effects in Assert.
5. For external services use a fake or `httpx.MockTransport`; never touch the
   real network.
6. Make sure `pytest`, `pyright`, `ruff check`, `ruff format --check` pass.

---

## 9. Needs clarification

- `pyright` does not check `tests/`, so types in tests are controlled only by
  pytest/ruff.
- Tests do not verify PostgreSQL behavior, which is used in Docker.
- There are no frontend tests and no end-to-end "frontend → backend" scenario.

---

## Related documents

- [README.md](README.md)
- [api-contract.md](api-contract.md)
- [rag.md](rag.md)
- [../ci-cd.md](../ci-cd.md)
