[English](../../en/backend/data-model.md) | Русский

# Модель данных

Backend хранит знания в двух таблицах PostgreSQL (локально — SQLite):
`knowledge_documents` и `knowledge_chunks`. Отдельной таблицы предприятий,
пользователей или истории нет. Модели описаны в
[`backend/app/models/knowledge.py`](../../../backend/app/models/knowledge.py),
создание таблиц — в `app/db/init_db.py` через `Base.metadata.create_all`.

---

## 1. ER-диаграмма

```mermaid
erDiagram
    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_CHUNKS : "содержит"

    KNOWLEDGE_DOCUMENTS {
        int id PK
        string enterprise_id
        string title
        string source_filename
        string source_path
        string content_hash
        string status
        string processed_path
        string mineru_task_id
        int chunk_count
        text error_message
        datetime created_at
        datetime updated_at
    }

    KNOWLEDGE_CHUNKS {
        int id PK
        int document_id FK
        string enterprise_id
        int chunk_index
        int page
        string section
        text content
        datetime created_at
    }
```

Связь: один документ — много чанков. Удаление документа удаляет чанки
(`cascade="all, delete-orphan"` на relationship и `ON DELETE CASCADE` на FK).

---

## 2. `knowledge_documents`

| Колонка | Тип SQLAlchemy | Nullable | Ограничения / смысл |
| --- | --- | --- | --- |
| `id` | Integer, PK, autoincrement | нет | внутренний id; в API `1..2 147 483 647` |
| `enterprise_id` | String(64) | нет | slug предприятия; индекс |
| `title` | String(500) | нет | отображаемое имя; из формы `title` или stem имени файла |
| `source_filename` | String(500) | нет | исходное имя файла (basename, санитизированное) |
| `source_path` | String(1024) | нет | путь относительно `KNOWLEDGE_DIR`, например `external/acme/<hash>_manual.pdf` |
| `content_hash` | String(64) | нет | SHA-256 содержимого |
| `status` | String(32) | нет | `uploaded`, `processing`, `processed`, `failed`; default `uploaded`; индекс |
| `processed_path` | String(1024) | да | путь к распакованному результату MinerU относительно `KNOWLEDGE_DIR`, например `processed/1/mineru` |
| `mineru_task_id` | String(256) | да | зарезервировано; **код нигде не записывает** это поле |
| `chunk_count` | Integer | нет | число актуальных чанков; default `0`; сбрасывается в `0` при `failed` |
| `error_message` | Text | да | безопасное сообщение последней ошибки обработки |
| `created_at` | DateTime(timezone=True) | нет | `server_default=now()` |
| `updated_at` | DateTime(timezone=True) | нет | `server_default=now()`, `onupdate=now()` |

**Ограничения и индексы:**

```text
UNIQUE (enterprise_id, content_hash)   -- дедупликация в рамках предприятия
INDEX  (enterprise_id, status)         -- очередь uploaded/processing
INDEX  (enterprise_id)                 -- фильтр по предприятию
INDEX  (status)                        -- служебный индекс
```

Следствия:

- одинаковый файл у **разных** предприятий разрешён;
- повторная загрузка того же содержимого у того же предприятия — `409`;
- `content_hash` не уникален глобально;
- `status` — обычная строка, без CHECK/ENUM в БД: значения задаёт Python
  `StrEnum KnowledgeDocumentStatus`. Прямая запись в БД может нарушить
  инвариант.

### 2.1 Статусы

```mermaid
stateDiagram-v2
    [*] --> uploaded: upload / sync
    uploaded --> processing: process / process-pending
    processing --> processed: MinerU + чанки
    processing --> failed: ошибка парсинга / MinerU / ФС
    failed --> processing: повторный process
    uploaded --> processing: повторный process
    processed --> [*]: delete
    failed --> [*]: delete
```

| Статус | Значение |
| --- | --- |
| `uploaded` | файл сохранён, ещё не обрабатывался; попадает в `process-pending` |
| `processing` | фоновая задача взяла документ |
| `processed` | MinerU отработал, чанки записаны, `chunk_count > 0` |
| `failed` | обработка упала; `error_message` заполнен, `chunk_count = 0` |

Переходы в коде:

- `mark_processing` разрешает `uploaded` и `failed`; для `processing` и
  `processed` — `409`;
- `process-pending` выбирает только `uploaded`;
- фоновая обработка `KnowledgeIngestionService.process_document` при
  `processed` сразу возвращает документ (идемпотентность на уровне сервиса);
- при ошибке транзакция откатывается, документ перечитывается и помечается
  `failed` с публичным сообщением.

---

## 3. `knowledge_chunks`

| Колонка | Тип SQLAlchemy | Nullable | Ограничения / смысл |
| --- | --- | --- | --- |
| `id` | Integer, PK, autoincrement | нет | id чанка, используется в `/search` (`chunk_id`) |
| `document_id` | Integer, FK → `knowledge_documents.id` | нет | `ON DELETE CASCADE`; индекс |
| `enterprise_id` | String(64) | нет | дублируется на чанке для фильтра в SQL; индекс |
| `chunk_index` | Integer | нет | порядковый номер внутри документа, с `0` |
| `page` | Integer | да | номер страницы (1-based), если известен |
| `section` | String(500) | да | последний заголовок на момент блока |
| `content` | Text | нет | текст фрагмента |
| `created_at` | DateTime(timezone=True) | нет | `server_default=now()` |

**Ограничения и индексы:**

```text
UNIQUE (document_id, chunk_index)      -- порядок чанков стабилен в рамках версии
INDEX  (document_id)
INDEX  (enterprise_id)
INDEX  (enterprise_id, document_id)    -- фильтр выборки для retrieval
```

Чанки пересоздаются при повторной обработке: `replace_chunks` удаляет все чанки
документа и вставляет новые в одной транзакции. Поэтому `chunk_id` может
измениться между переиндексациями, а `chunk_index` — сохранить позицию.

---

## 4. `enterprise_id`: как работает изоляция

`enterprise_id` — строка, а не внешний ключ. Отдельной таблицы `enterprises`
нет.

- Каждый документ и **каждый** чанк содержат `enterprise_id`.
- Все запросы репозитория фильтруют по `enterprise_id`:
  - `get_document` — `id + enterprise_id`;
  - `list_documents` — `enterprise_id`;
  - `list_documents_by_status` — `enterprise_id + status`;
  - `list_chunks` — `enterprise_id` (+ опционально `document_id IN (...)`);
  - `count_chunks`, `get_document_by_hash`, `get_document_by_source` — тоже.
- `document_ids` в `/search` и `/ask` не могут обойти фильтр: запрос всё равно
  ограничен `enterprise_id`.
- Чужой `document_id` в пути даёт `404`, а не `403` — существование ресурса не
  раскрывается.

**Ограничение:** это изоляция данных, а не авторизация. Аутентификации нет,
`enterprise_id` выбирает клиент. Настоящая проверка прав (кто может читать
какое предприятие) — не реализована.

**Группового режима нет.** Если клиент передаст `enterprise_id=group`, это будет
обычный отдельный slug, а не агрегат всех предприятий. Frontend использует
`group` только в мок-движке.

---

## 5. Связь с файловым хранилищем и S3

```text
KNOWLEDGE_DIR/
├── external/
│   ├── <enterprise-component>/<sha256>_<safe-name>   # загрузка через API
│   └── <file>                                        # legacy flat inbox для /sync
└── processed/
    └── <document_id>/mineru/...                      # распакованный ZIP MinerU
```

- `<enterprise-component>` — санитизированный `enterprise_id`; если строка
  изменилась при санитизации, добавляется `-<sha256[:12]>` для устойчивости.
- `<safe-name>` — basename, разрешённые расширения, обрезка до 80 символов stem.
- `source_path` хранит путь относительно `KNOWLEDGE_DIR`, S3-ключ совпадает с
  этим путём (`external/...`).
- S3 дополнительно хранит `processed/<document_id>/mineru.zip`.

Подробнее о безопасной распаковке и парсинге: [rag.md](rag.md).

---

## 6. Миграции и эволюция схемы

- `AUTO_CREATE_TABLES=true` (по умолчанию) — при старте вызывается
  `Base.metadata.create_all()`.
- Alembic **не подключён**; миграций нет, `infra/db/init/001_bootstrap.sql`
  содержит только комментарии.
- `create_all` не изменяет существующие таблицы: при эволюции схемы нужны
  ручные миграции или пересоздание БД.

Перед production: включить Alembic, выключить `AUTO_CREATE_TABLES`, добавить
миграции и процедуру отката.

---

## 7. Требует уточнения

- `mineru_task_id` объявлен в модели, но нигде не записывается — фактически
  мёртвое поле (задел).
- Формат времени (`timezone=True`) зависит от БД; SQLite может вернуть
  naive datetime. В API это ISO 8601 строка, но точная зона не гарантируется.
- Нет ограничения CHECK на `status`; инвариант держится только кодом.
- Нет полей `size`, `kind`, `pages`, `normalized_score`, которые ожидает
  frontend; см. [../frontend/integration.md](../frontend/integration.md).

---

## Связанные документы

- [README.md](README.md)
- [api-contract.md](api-contract.md)
- [rag.md](rag.md)
- [configuration.md](configuration.md)
