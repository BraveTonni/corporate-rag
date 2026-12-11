# Corporate RAG System

Корпоративная RAG-система для группы компаний: FastAPI backend, PostgreSQL,
SeaweedFS (S3), Qdrant, MinerU и DeepSeek, а также Next.js-интерфейс. Весь стек
поднимается **одной командой** из корня репозитория.

## Быстрый старт

Нужен Docker: Docker Desktop (Windows/macOS) или Docker Engine с плагином
**Compose v2.20+** (Linux) — проверка `docker compose version`. Первая сборка
образов скачивает зависимости, поэтому нужен интернет и ~10 ГБ свободного места.
GPU не нужен для базового стека: MinerU запускается отдельным профилем.
Для разработки без Docker: Python 3.12+ и uv (backend), Node.js 22 и npm
(frontend).

Из корня репозитория:

```powershell
# Windows PowerShell
.\scripts\up.ps1
```

```sh
# Linux, macOS, WSL, Git Bash
sh scripts/up.sh
```

Это единственная обязательная команда. Скрипт создаёт недостающие
`infra/.env`, `backend/.env`, `frontend/.env` из шаблонов `.env.example`
(существующие файлы не перезаписывает) и запускает `docker compose up --build`.

После старта (API ждёт готовности PostgreSQL и S3, первый build занимает минуты):

| Что | URL |
| --- | --- |
| Frontend (RAG Studio) | <http://localhost:3000> |
| API (FastAPI) | <http://localhost:8000> |
| Swagger UI | <http://localhost:8000/docs> |
| ReDoc | <http://localhost:8000/redoc> |
| Health (liveness) | <http://localhost:8000/health> |
| SeaweedFS S3 endpoint | <http://localhost:8333> (S3 API, без веб-интерфейса) |
| Qdrant HTTP | <http://localhost:6333> |
| Qdrant gRPC | `localhost:6334` |
| MinerU (только профиль `mineru`) | <http://localhost:8001/v1/health> |

Проверка и остановка:

```powershell
docker compose ps                        # db, seaweedfs, api — healthy
curl.exe http://localhost:8000/health   # {"status":"ok","app":"Hackathon API","version":"0.1.0"}
curl.exe -I http://localhost:3000/      # HTTP 200

docker compose down
```

Если PowerShell блокирует выполнение локальных скриптов:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\up.ps1
```

Можно и без скрипта — скопировать env-файлы вручную и выполнить привычную
команду `docker compose up --build`:

```powershell
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
docker compose up --build
```

Для RAG-ответов через API впишите `LLM_API_KEY` в `backend/.env`. Для разбора
документов нужен MinerU: локальный профиль с NVIDIA GPU
(`.\scripts\up.ps1 -Mineru` / `sh scripts/up.sh --mineru`) или внешний API через
`MINERU_API_URL` в `backend/.env`.

## Что запускается

| Сервис | Роль | Порт на хосте | Профиль Compose |
| --- | --- | --- | --- |
| `web` | Next.js production-сборка (мок-движок RAG) | 3000 | всегда |
| `api` | FastAPI: документы, поиск, `/ask` | 8000 | всегда |
| `db` | PostgreSQL 17 | не публикуется | всегда |
| `seaweedfs` | S3-compatible хранилище исходников и архивов | 8333 | всегда |
| `qdrant` | векторная БД, задел под dense-поиск | 6333, 6334 | всегда |
| `mineru` | MinerU 4.x + vLLM для разбора PDF/DOCX | 8001 | `mineru` (нужен GPU) |

Без профиля поднимаются `web`, `api`, `db`, `seaweedfs`, `qdrant`. Qdrant
backend пока не использует. Модульные compose-файлы и схема `include` описаны в
[docs/infrastructure/compose.md](docs/infrastructure/compose.md).

## Демо-сценарий

**Frontend (работает сразу, без backend).** Откройте <http://localhost:3000>:

1. Чат → вопрос «Какая выручка группы в Q3 2025 и что её снизило?» → имитация
   стрима, цитаты `[1] [2]`, панель источников.
2. Клик по цитате → документ открывается на подсвеченном фрагменте.
3. Переключите область данных на предприятие → ответ только по его документам.
4. Спросите «Какая погода завтра в Париже?» → честный отказ вместо
   галлюцинации.
5. `/sources` → загрузите `.md`/`.txt` → очередь индексации → документ сразу
   находится поиском.

Frontend пока работает на мок-движке и к API не обращается — это ожидаемо; см.
[frontend/README.md](frontend/README.md) и
[docs/frontend/integration.md](docs/frontend/integration.md).

**API (Swagger <http://localhost:8000/docs>).** Загрузите документ, обработайте
его и задайте вопрос:

```powershell
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents" `
  -F "file=@README.md" -F "title=README"

# id из ответа, например 1
curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents/1/process"

curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/search" `
  -H "Content-Type: application/json" `
  -d '{"query":"как запустить стек", "top_k":5}'

curl.exe -X POST "http://localhost:8000/api/v1/enterprises/acme/knowledge/ask" `
  -H "Content-Type: application/json" `
  -d '{"question":"как запустить стек?", "top_k":5}'
```

Загрузка и список документов работают всегда. `/process` требует доступный
MinerU (иначе документ помечается `failed`), `/ask` требует `LLM_API_KEY`
(иначе `502`), без контекста `/ask` честно возвращает отказ без вызова LLM.
Полный список эндпоинтов — в [backend/README.md](backend/README.md#api).

## Стек и архитектура

| Слой | Технологии |
| --- | --- |
| Frontend | Next.js 16.5 (App Router), React 19.3, TypeScript 5.9, TailwindCSS 4.3, HeroUI 3.2, npm |
| Backend | FastAPI, Python 3.12+ (CI — 3.13), асинхронный SQLAlchemy 2, Pydantic v2, uv |
| Хранилища | PostgreSQL 17, SeaweedFS (S3), Qdrant (задел) |
| Обработка документов | MinerU 4.4.x (HTTP API, профиль `mineru`, GPU) |
| LLM | DeepSeek (`https://api.deepseek.com/v1`, OpenAI-compatible) |
| Оркестрация | Docker Compose: корневой `compose.yaml` собирает модули через `include` |

```mermaid
flowchart LR
    U["Браузер / curl"] --> WEB["web :3000<br/>Next.js, мок-движок"]
    U -->|Swagger, API| API["api :8000<br/>FastAPI"]
    WEB -.->|"интеграция ещё не сделана"| API
    API --> DB[("db<br/>PostgreSQL 17")]
    API --> S3[("seaweedfs<br/>S3 :8333")]
    API --> MU["mineru<br/>профиль mineru, GPU"]
    API --> LLM["DeepSeek API"]
    QD[("qdrant<br/>задел")] -.-> API
```

Подробная архитектура и границы — [docs/architecture.md](docs/architecture.md).

## Переменные окружения

Compose интерполирует переменные из трёх шаблонов, они же — шаблоны быстрого
старта (`.env` не коммитятся, `.gitignore` их исключает):

| Файл | Что задаёт |
| --- | --- |
| [`infra/.env.example`](infra/.env.example) | образы, порты и bind-адреса, PostgreSQL, S3, Qdrant, MinerU |
| [`backend/.env.example`](backend/.env.example) | API, CORS, DeepSeek (`LLM_*`), MinerU, RAG, S3 feature flag |
| [`frontend/.env.example`](frontend/.env.example) | образ, bind-адрес и порт frontend |

Все переменные, которые использует compose (`${POSTGRES_USER}`, `${API_PORT}`,
`${LLM_API_KEY}` и т.д.), покрыты этими шаблонами; отдельный корневой `.env` не
нужен. Скрипты `scripts/up.*` копируют шаблоны автоматически. Секреты
(`LLM_API_KEY`, `POSTGRES_PASSWORD`, `S3_SECRET_KEY`, `QDRANT_API_KEY`) — только
в локальных `.env`.

Порты меняются в env-файлах без правки compose: `API_PORT`, `FRONTEND_PORT`,
`S3_PORT`, `QDRANT_HTTP_PORT`, `QDRANT_GRPC_PORT`, `MINERU_PORT`, а bind-адреса —
через `*_BIND` (по умолчанию `127.0.0.1`). Полная таблица переменных backend —
[backend/README.md](backend/README.md#переменные-окружения).

## Чистый старт и сброс данных

```powershell
docker compose down -v

# необратимо: удалить данные PostgreSQL и объекты S3/Qdrant
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue infra\db\data\pgdata
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue -Exclude '.gitkeep' infra\seaweedfs\data\*, infra\qdrant\data\*

.\scripts\up.ps1   # поднять заново
```

```sh
docker compose down -v
rm -rf infra/db/data/pgdata
rm -rf infra/seaweedfs/data/* infra/qdrant/data/*

sh scripts/up.sh
```

`docker compose down -v` не удаляет bind-данные (`infra/*/data`, `backend/knowledge`)
— их нужно чистить вручную и осознанно. Backup и восстановление описаны в
[docs/infrastructure/operations.md](docs/infrastructure/operations.md).

## Troubleshooting

| Симптом | Причина и действие |
| --- | --- |
| `docker compose` не видит переменные, `env file ... not found` | не созданы env-файлы — запустите `scripts/up.*` или скопируйте шаблоны вручную |
| `compose ... include` не поддерживается | старый Compose — обновите до v2.20+ |
| `docker compose up` не стартует, порт занят | занят 3000/8000/8333/6333 — измените `*_PORT` в env или остановите процесс |
| `db` unhealthy или `api` падает в цикле с `no pg_hba.conf entry` / `database "hackathon" does not exist` | прерванная первая инициализация PostgreSQL: `infra/db/data/pgdata` остался полупустым, и entrypoint пропускает инициализацию. Остановите стек, удалите `infra/db/data/pgdata` и запустите заново — см. [Чистый старт и сброс данных](#чистый-старт-и-сброс-данных) |
| `api` unhealthy, в логах `Missing S3 settings` | `S3_ENABLED=true` без ключей: возьмите свежий `backend/.env` из шаблона (ключи приходят из `infra/.env`) |
| `/ask` → `502` | пустой или неверный `LLM_API_KEY` — заполните `backend/.env` и перезапустите `api` |
| `/ask` → `503 LLM is not configured` | пустые `LLM_BASE_URL`/`LLM_MODEL` в `backend/.env` |
| `/process` → `503 MinerU is not configured` | пустой `MINERU_API_URL` |
| Документ `failed` при обработке | MinerU не запущен: `-Mineru`/`--mineru` или внешний `MINERU_API_URL` |
| Frontend показывает демо-данные, а не документы API | ожидаемо: frontend на мок-движке, интеграция не сделана |
| MinerU не стартует | нет NVIDIA GPU/Container Toolkit, мало памяти или идёт долгая сборка образа |

Полный troubleshooting и health-чеклист — в
[docs/infrastructure/operations.md](docs/infrastructure/operations.md#7-troubleshooting).

## Документация

- [backend/README.md](backend/README.md) — API, слои, переменные, тесты
- [frontend/README.md](frontend/README.md) — экраны, мок-движок, качество кода
- [infra/README.md](infra/README.md) — PostgreSQL, S3, Qdrant, MinerU
- [docs/README.md](docs/README.md) — карта документации
- [docs/infrastructure/operations.md](docs/infrastructure/operations.md) — эксплуатация, backup, troubleshooting
- [docs/architecture.md](docs/architecture.md) — архитектура и потоки данных
- [backend/AGENTS.md](backend/AGENTS.md) — правила разработки backend

## Структура репозитория

```text
compose.yaml              # корневой оркестратор (include)
scripts/
├── up.ps1                # одна команда запуска (Windows)
└── up.sh                 # одна команда запуска (Linux/macOS/WSL/Git Bash)
infra/
├── compose.yaml          # PostgreSQL, SeaweedFS, Qdrant, MinerU
├── .env.example
└── mineru/Dockerfile
backend/
├── compose.yaml          # FastAPI API
├── app/                  # api -> services -> repositories -> models/db
├── tests/
├── .env.example          # API для Docker
└── .env.local.example    # API для локального uvicorn
frontend/
├── compose.yaml          # Next.js web (профили dev/prod)
├── app/, components/, lib/, notes/
└── .env.example
docs/                     # docs-as-code: архитектура, API, инфраструктура
```
