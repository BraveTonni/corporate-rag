# Corporate RAG System

Корпоративная RAG-система для группы компаний: FastAPI backend, PostgreSQL,
SeaweedFS S3, Qdrant, MinerU и DeepSeek.

## Модульная структура Compose

```text
compose.yaml              # корневой оркестратор (include)
├── infra/compose.yaml    # PostgreSQL, SeaweedFS, Qdrant, MinerU
└── backend/compose.yaml  # FastAPI API
# frontend/compose.yaml   # добавить, когда появится frontend
```

Каждый модуль имеет свой `.env.example`:

```text
infra/.env.example        # образы, порты, БД, S3, Qdrant, MinerU
backend/.env.example      # API, DeepSeek, RAG, S3 feature flag
backend/.env.local.example # локальный uvicorn без Docker
```

## Запуск всего стека

```powershell
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
# заполнить LLM_API_KEY в backend/.env

docker compose up --build
```

С MinerU (нужен NVIDIA GPU):

```powershell
docker compose --profile mineru up --build
```

FastAPI: <http://localhost:8000>, Swagger: <http://localhost:8000/docs>.

Остановка:

```powershell
docker compose down
```

## Модули отдельно

```powershell
cd infra
Copy-Item .env.example .env
docker compose up -d          # только инфраструктура
```

```powershell
cd backend
Copy-Item .env.local.example .env
uv sync
uv run uvicorn app.main:app --reload
```

## Frontend

Frontend в этом репозитории пока отсутствует. Когда появится
`frontend/compose.yaml` и `frontend/.env`, раскомментируйте соответствующий
`include` в корневом [compose.yaml](compose.yaml) — сервисы попадут в общую
сеть и проект `corporate-rag`.

## Документация

- [backend/README.md](backend/README.md)
- [infra/README.md](infra/README.md)
- [backend/AGENTS.md](backend/AGENTS.md)
