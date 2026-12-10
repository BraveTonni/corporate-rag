# Infrastructure

Оркестрация, PostgreSQL и MinerU вынесены из `backend/` в эту папку.
Dockerfile API остаётся в `backend/`, потому что его build context — исходники backend.

```text
infra/
├── compose.yaml          # API + PostgreSQL + MinerU
├── .env.example          # переменные Docker-окружения (без секретов)
├── mineru/
│   └── Dockerfile        # self-contained MinerU 4.x + модели
└── db/
    ├── data/             # PGDATA (data/pgdata), создаётся Docker, не коммитится
    └── init/             # SQL-бутстрап PostgreSQL
```

## Быстрый старт

```powershell
cd infra
Copy-Item .env.example .env
docker compose up --build
```

API: <http://localhost:8000>, Swagger: <http://localhost:8000/docs>.

С MinerU (нужен NVIDIA GPU и NVIDIA Container Toolkit):

```powershell
docker compose --profile mineru up --build
```

Первый запуск `mineru` — это сборка большого образа: официальная база vLLM,
MinerU 4.x и скачивание моделей. Нужны свободное место, интернет и GPU.
Без профиля `mineru` API, база и загрузка документов работают, но новые
документы не будут обработаны.

## База данных

PostgreSQL хранит данные в `infra/db/data/pgdata/` (bind mount). Каталог исключён
из git. Схема приложения создаётся при старте API (`AUTO_CREATE_TABLES=true`),
SQL-бутстрап лежит в `infra/db/init/`.

```powershell
# Остановить
docker compose down

# Полностью удалить данные PostgreSQL (необратимо)
docker compose down
Remove-Item -Recurse -Force .\db\data\pgdata
```

Резервная копия:

```powershell
docker compose exec -T db pg_dump -U postgres -d hackathon > db\backup.sql
```

Если в `.env` изменены `POSTGRES_USER`/`POSTGRES_DB`, подставьте их в команду.

## MinerU

`infra/mineru/Dockerfile` собирает образ из официального `vllm/vllm-openai` и
пакета `mineru[torch]` с уже скачанными моделями. Compose собирает его при
`--profile mineru --build`, поэтому отдельный ручной build не обязателен.

Можно заменить образ на заранее собранный:

```powershell
$env:MINERU_IMAGE = "registry.example/mineru:4.4.3"
docker compose --profile mineru up
```

Для внешнего MinerU API уберите профиль `mineru` и переопределите `MINERU_API_URL`
в `environment` сервиса `api` в `compose.yaml`.

## Переменные

Скопируйте `.env.example` в `.env`; файл `.env` не коммитится. Секреты LLM
(`LLM_API_KEY`) и пароль PostgreSQL задаются только в окружении. Смените
`POSTGRES_PASSWORD` перед shared-развёртыванием.
