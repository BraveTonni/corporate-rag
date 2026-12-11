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
| `pytest-cov` | добавлен в dev-зависимости (`>=7.1.0`); coverage-конфиг, порог и CI-команда не заданы |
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
uv run pytest
uv run pyright
uv run ruff check .
uv run ruff format --check .
```

В CI (`.github/workflows/backend-ci.yml`) выполняются те же команды в job
`quality` после `uv sync --frozen`; coverage в CI не запускается. Фактический
результат последнего запуска в этой документации не подтверждён; см.
[../ci-cd.md](../ci-cd.md).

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
- фейки `FakeLLM`, `FailingLLM`, `TimeoutLLM`, `UpstreamErrorLLM`, `FakeS3`;
- в `test_knowledge_ingestion_helpers.py` — `httpx.MockTransport` для MinerU и
  временные каталоги;
- `monkeypatch` подменяет фоновую задачу и лимит загрузки.

Реальный `backend/knowledge/external` и `backend/knowledge/processed` тестами не
изменяются.

---

## 4. Стиль AAA

Каждый тест пишется по принципу **Arrange → Act → Assert**; в теле явно
разделяются блоки комментариями, если тест длиннее нескольких строк.

Пример из `tests/test_health.py`:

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

Всего на коммите `648da1a` — **80 test-функций** (parametrize добавляет
дополнительные кейсы).

| Файл | Кол-во | Что проверяет |
| --- | --- | --- |
| `test_health.py` | 2 | smoke `/health`, `/` |
| `test_system_contract.py` | 2 | точный JSON-контракт `/health` и `/` |
| `test_knowledge_api.py` | 17 | upload (201, дубликат 409, S3 502, лимит 413), sync, изоляция предприятий, поиск по нескольким документам, `/ask` без контекста (LLM не вызывается), несколько документов, `insufficient`, `502/504`, 404, 422, `process` 202, delete 204 + каскад, границы id |
| `test_knowledge_ingestion.py` | 4 | обработка создаёт чанки, S3-архив, восстановление исходника из S3, failed-статус |
| `test_knowledge_ingestion_helpers.py` | 32 | санитизация имён, path traversal, symlink, лимиты ZIP, parser structured/content_list/markdown, chunking, MinerU-флоу через `MockTransport`, таймауты, безопасные ошибки |
| `test_knowledge_search.py` | 8 | токенизация ru/en, ранжирование, стоп-слова, пустой корпус, tie-break, limit, mixed-language |
| `test_llm_client.py` | 9 | OpenAI payload, отсутствие `Authorization` без ключа, not configured, timeout, HTTP-ошибка без тела, невалидный JSON/choices/content, URL без дублирования `/chat/completions` |
| `test_s3_storage.py` | 6 | создание bucket, идемпотентность, put/get, delete prefix, невалидный ключ, обёртка ошибок |

Проверяемые инварианты:

- изоляция предприятий в API и retrieval;
- отказ без контекста **без вызова LLM**;
- несколько документов в ответе (`documents_used`, `sources`);
- `404`, `409`, `413`, `422`, `502`, `503`, `504`;
- path traversal и symlink в ZIP;
- безопасные сообщения об ошибках без утечки URL/ключей;
- стабильность контракта `/health` и `/`.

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
| Покрытие (coverage) | `pytest-cov` добавлен в dev-зависимости, но порог покрытия не задан, конфигурации нет, CI coverage не запускает |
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

- Заявленное в README «покрытие» не измеряется: `pytest-cov` установлен, но
  конфигурации coverage, порога и команды в CI нет.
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
