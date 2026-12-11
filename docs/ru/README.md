[English](../en/README.md) | Русский

# Документация corporate RAG system

Документация как код (docs-as-code): только Markdown в git, перекрёстные ссылки,
Mermaid-схемы, никаких бинарных артефактов и внешних wiki. Источник истины —
код в этом репозитории; при расхождении документация считается устаревшей и
исправляется вместе с кодом.

**Что описано:** корпоративная RAG-система демонстрационной группы компаний: FastAPI
backend, PostgreSQL, SeaweedFS S3, Qdrant, MinerU и DeepSeek, а также Next.js
frontend-прототип, инфраструктура Docker Compose и CI/CD.

**Состояние кода, по которому проверена документация:** ветка `main` на момент
последнего обновления соответствующего документа; точку сверки показывает
история git самого файла.

---

## Легенда статусов

| Статус | Значение |
| --- | --- |
| ✅ реализовано | есть в коде и покрыто тестами или явно проверяемым поведением |
| 🟡 частично | есть в коде, но с ограничениями; ограничения описаны текстом |
| ⛔ не реализовано | отсутствует в коде; может быть заделом или планом |
| 🧪 инфраструктура | сервис поднимается, но приложением не используется |

Статусы проставляются по фактическому коду, а не по README или заметкам.
Где README/заметки расходятся с кодом, это явно отмечено в разделе
«Требует уточнения» соответствующего документа.

---

## Карта документации

### Общее

| Документ | О чём |
| --- | --- |
| [architecture.md](architecture.md) | общая архитектура: frontend → API → services → PostgreSQL / S3 / MinerU / LLM; потоки данных; границы и статусы |
| [ci-cd.md](ci-cd.md) | GitHub Actions, Trivy, Dependabot, ветки `main` / `backend` / `docs`, что и когда запускается |
| [operations/mineru-processing.md](operations/mineru-processing.md) | статус и передача работы по пакетной обработке MinerU |

### Backend

| Документ | О чём |
| --- | --- |
| [backend/README.md](backend/README.md) | обзор backend, слои, структура каталогов, быстрый старт |
| [backend/api-contract.md](backend/api-contract.md) | все реальные HTTP-эндпоинты, схемы запросов/ответов, коды ошибок, curl-примеры |
| [backend/data-model.md](backend/data-model.md) | `knowledge_documents`, `knowledge_chunks`, `enterprise_id`, жизненный цикл, индексы |
| [backend/rag.md](backend/rag.md) | ingestion, MinerU, парсинг, чанкинг, гибридный поиск (BM25 + Qdrant), реранкер, DeepSeek, цитаты, отказ `insufficient` |
| [backend/configuration.md](backend/configuration.md) | переменные окружения, значения по умолчанию, валидация, секреты |
| [backend/testing.md](backend/testing.md) | слои тестов, AAA, pytest / pyright / ruff, покрытие, что не проверяется |

### Frontend

| Документ | О чём |
| --- | --- |
| [frontend/README.md](frontend/README.md) | экраны, состояние, мок-движок, стек, запуск, ограничения |
| [frontend/integration.md](frontend/integration.md) | фактический контракт backend, маппинг полей, разрывы, план подключения |

### Инфраструктура

| Документ | О чём |
| --- | --- |
| [infrastructure/compose.md](infrastructure/compose.md) | корневой и модульные compose-файлы, env-файлы, профили, порты |
| [infrastructure/services.md](infrastructure/services.md) | PostgreSQL, SeaweedFS, Qdrant, MinerU: назначение, тома, healthcheck |
| [infrastructure/operations.md](infrastructure/operations.md) | запуск, health-проверки, backup/reset, troubleshooting |

Эксплуатационные runbook'и (пошаговые процедуры) — в
[docs/runbooks/](../runbooks/README.md).

---

## С чего начать

- **Хочу поднять стек:** [../../README.md](../../README.md#quick-start) → [infrastructure/operations.md](infrastructure/operations.md) → [infrastructure/compose.md](infrastructure/compose.md).
- **Хочу вызвать API:** [backend/api-contract.md](backend/api-contract.md) → [backend/configuration.md](backend/configuration.md).
- **Разбираюсь, как работает RAG:** [backend/rag.md](backend/rag.md) → [backend/data-model.md](backend/data-model.md).
- **Подключаю frontend к backend:** [frontend/integration.md](frontend/integration.md).
- **Смотрю, как устроен проект целиком:** [architecture.md](architecture.md).

---

## Границы и важные оговорки

1. **Аутентификации и авторизации нет.** `enterprise_id` — это параметр пути,
   а не проверенный принципал. Изоляция предприятий реализована как фильтр в SQL,
   но любой клиент может указать любой `enterprise_id`. Подробнее:
   [backend/api-contract.md](backend/api-contract.md).
2. **Группового режима на backend нет.** Значение `group` во frontend — это
   клиентская конвенция мок-движка. Backend не агрегирует документы нескольких
   предприятий. Подробнее: [frontend/integration.md](frontend/integration.md).
3. **Frontend пока не подключён к backend.** `frontend/lib/api.ts` — фасад
   мок-движка; сетевых запросов (`fetch`, `EventSource`) в коде frontend нет.
   Подробнее: [frontend/README.md](frontend/README.md).
4. **Qdrant используется только гибридным поиском.** Сервис поднимается в
   `infra/`, backend эмбеддирует чанки и ищет в нём ближайших соседей
   (семантическая стадия гибридного поиска); при недоступности Qdrant поиск
   деградирует до BM25-only. Подробнее:
   [infrastructure/services.md](infrastructure/services.md).
5. **CI-конфигурация описана по файлам workflow.** Фактический результат
   последнего запуска в GitHub Actions в этой документации не подтверждён и не
   утверждается, что CI зелёный. Подробнее: [ci-cd.md](ci-cd.md).
6. **Секретов в документации нет.** Все ключи и пароли — только имена переменных
   и требования к ним. Реальные значения лежат в локальных `.env` и не коммитятся.

---

## Как поддерживать docs-as-code

- Каталог `docs/` — единственное место документации; при изменении API,
  схемы БД, переменных окружения или compose обновляйте соответствующий файл в
  том же pull request.
- Ссылки — относительные, от файла к файлу; якоря — в `kebab-case`.
- Mermaid-схемы должны оставаться валидными: не используйте HTML и сложные
  символы внутри подписей узлов без кавычек.
- Не вставляйте сгенерированные артефакты, скриншоты и секреты.
- Проверяйте ссылки перед коммитом (например, скриптом, который читает
  Markdown-ссылки и проверяет существование файлов).
