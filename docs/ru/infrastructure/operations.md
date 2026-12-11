[English](../../en/infrastructure/operations.md) | Русский

# Операции: запуск, проверки, backup, troubleshooting

Практическое руководство по эксплуатации стека: первый запуск, health-проверки,
остановка, резервное копирование, сброс и типовые проблемы. Теоретическая часть —
в [compose.md](compose.md) и [services.md](services.md).

> Команды с удалением данных необратимы. Перед удалением проверяйте путь и
> делайте backup.

---

## 1. Требования

| Сценарий | Что нужно |
| --- | --- |
| Весь стек | Docker + Docker Compose с поддержкой `include` |
| MinerU | NVIDIA GPU + NVIDIA Container Toolkit; иначе внешний MinerU API |
| Backend локально | Python 3.12+, [uv](https://docs.astral.sh/uv/) |
| Frontend локально | Node.js 22 (CI/Docker) и npm |

---

## 2. Первый запуск

Самый короткий путь — одна команда из корня репозитория: она создаёт недостающие
env-файлы из шаблонов (существующие не перезаписывает) и запускает
`docker compose up -d --build`.

```sh
just up
```

С MinerU (GPU):

```sh
just up-mineru
```

Вручную:

```powershell
# из корня репозитория
Copy-Item infra/.env.example infra/.env
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env

# откройте backend/.env и заполните LLM_API_KEY (и при необходимости MINERU_*)
docker compose up --build
```

Проверить, что конфигурация compose валидна, можно без запуска:

```powershell
docker compose config > $null
docker compose --profile mineru config > $null
```

С MinerU (GPU):

```powershell
docker compose --profile mineru up --build
```

Ожидаемые адреса:

| Что | URL |
| --- | --- |
| API | <http://localhost:8000> |
| Swagger | <http://localhost:8000/docs> |
| Health | <http://localhost:8000/health> |
| Frontend | <http://localhost:3000> |
| SeaweedFS S3 | <http://localhost:8333> |
| Qdrant HTTP | <http://localhost:6333> |
| MinerU (внешний) | <http://localhost:8001> |

Первый запуск MinerU — долгая сборка образа с моделями; healthcheck имеет
`start_period: 120 s`, поэтому не считайте контейнер упавшим сразу.

---

## 3. Health-проверки

```powershell
# API: liveness (не проверяет БД/S3/MinerU/LLM!)
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/

# документы предприятия
curl.exe "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents?limit=5"

# frontend
curl.exe -I http://localhost:3000/

# PostgreSQL (psql, а не pg_isready: он не проверяет наличие БД)
docker compose exec db psql -U postgres -d hackathon -tAc "select 1"

# MinerU (если профиль включён)
curl.exe http://localhost:8001/v1/health

# S3: TCP-проверка порта
Test-NetConnection 127.0.0.1 -Port 8333
```

Важно: `/health` — это **liveness**, он вернёт `ok`, даже если S3, MinerU или
LLM недоступны. Для диагностики используйте логи и реальные операции
(загрузка/обработка/`ask`).

Логи:

```powershell
docker compose logs -f api
docker compose logs -f db
docker compose logs -f mineru
docker compose ps
```

---

## 4. Остановка и сброс

```powershell
# остановить контейнеры
docker compose down

# остановить и удалить контейнеры (bind-данные остаются)
docker compose down -v
```

Bind-данные `down -v` не удаляет. Удаление — вручную и осознанно:

```powershell
# PostgreSQL (необратимо)
Remove-Item -Recurse -Force .\infra\db\data\pgdata

# S3-объекты (необратимо)
Remove-Item -Recurse -Force .\infra\seaweedfs\data\*

# Qdrant (сейчас не используется)
Remove-Item -Recurse -Force .\infra\qdrant\data\*

# локальный кэш knowledge (необратимо; S3-копии при S3_ENABLED=true остаются)
Remove-Item -Recurse -Force .\backend\knowledge\processed\*
Remove-Item -Recurse -Force .\backend\knowledge\external\*
```

После сброса PostgreSQL таблицы создадутся заново при старте API
(`AUTO_CREATE_TABLES=true`).

---

## 5. Backup и restore

### 5.1 PostgreSQL

```powershell
# из корня репозитория
docker compose exec -T db pg_dump -U postgres -d hackathon > infra\db\backup.sql
```

Восстановление в пустую БД:

```powershell
Get-Content infra\db\backup.sql | docker compose exec -T db psql -U postgres -d hackathon
```

- `infra/db/backup.sql` и `*.dump` исключены из git.
- Если меняли `POSTGRES_USER`/`POSTGRES_DB`, подставьте их.
- Для больших БД используйте `pg_dump -Fc` и `pg_restore`.

### 5.2 S3 (SeaweedFS)

Простейший консистентный backup — при остановленных сервисах:

```powershell
docker compose stop seaweedfs
Compress-Archive -Path infra\seaweedfs\data\* -DestinationPath infra\seaweedfs-backup.zip
docker compose start seaweedfs
```

Либо используйте S3-клиент (`mc`, `aws s3 sync`) с ключами из `infra/.env`.
Помните: bucket содержит исходники и архивы MinerU, которые могут быть
конфиденциальными.

### 5.3 Локальный `knowledge/`

`backend/knowledge/external` и `processed` — рабочий кэш. При
`S3_ENABLED=true` исходники и архивы восстанавливаются из S3, поэтому кэш можно
потерять без потери данных; при `S3_ENABLED=false` это единственная копия.

---

## 6. Локальный запуск без Docker

### Backend

```powershell
cd backend
Copy-Item .env.local.example .env
uv sync
uv run uvicorn app.main:app --reload
```

По умолчанию SQLite `./app.db` и `S3_ENABLED=false`. Для обработки нужен
доступный MinerU (`MINERU_API_URL`); можно указать внешний API.

### Frontend

```powershell
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev     # http://localhost:3000
```

Frontend пока работает на мок-движке и к API не обращается — backend для него
не обязателен.

---

## 7. Troubleshooting

| Симптом | Вероятная причина | Действие |
| --- | --- | --- |
| `api` не стартует, в логах `Missing S3 settings` | `S3_ENABLED=true`, но не заданы endpoint/access/secret/bucket | задать `S3_*` в env (в Docker ключи приходят из `infra/.env`) |
| `api` не стартует, `KNOWLEDGE_CHUNK_OVERLAP must be smaller...` | overlap ≥ chunk size | уменьшить `KNOWLEDGE_CHUNK_OVERLAP` |
| `api` не стартует с `ValueError`, `APP_ENV` | недопустимое значение | `local|test|docker|production` |
| `docker compose` не видит переменные | нет одного из `.env` | создать `infra/.env`, `backend/.env`, `frontend/.env` |
| Обработка документа `failed` | MinerU не запущен/недоступен, `MINERU_API_URL` неверный, GPU OOM | `docker compose --profile mineru up`, проверить `MINERU_API_URL`, логи `mineru` |
| `POST .../process` → `503 MinerU is not configured` | пустой `MINERU_API_URL` | задать URL MinerU |
| Документ «завис» в `processing` | рестарт API во время обработки | нет авто-recovery; повторить `POST .../process` (статус `processing` даст `409`) — при необходимости обновить статус вручную/через БД |
| `/ask` → `503 LLM is not configured` | не заданы `LLM_BASE_URL` и/или `LLM_MODEL` | заполнить `.env`, перезапустить API |
| `/ask` → `502` | LLM вернул ошибку/невалидный ответ | проверить ключ, квоты, доступность провайдера, логи |
| `/ask` → `504` | таймаут LLM | увеличить `LLM_TIMEOUT_SECONDS` или проверить сеть |
| `/ask` всегда `insufficient` | пустая БД, документы не `processed`, слишком строгие настройки | проверить `GET /documents`, обработать документы, снизить `RAG_MIN_SCORE`/`top_k` |
| Загрузка → `413` | файл больше `KNOWLEDGE_MAX_UPLOAD_BYTES` | увеличить лимит или уменьшить файл |
| Загрузка → `409` | такой же SHA-256 уже есть у предприятия | удалить старый документ или загрузить другой файл |
| Загрузка → `400` | пустой файл, неподдерживаемое расширение/имя | допустимые расширения: pdf, docx, xlsx, pptx, html, htm, md, txt |
| `422` на `enterprise_id` | не проходит regex | латиница/цифры, `_`, `-`; начинать с буквы/цифры; ≤ 64 символов |
| CORS-ошибка из браузера | `CORS_ORIGINS` не содержит `http://localhost:3000` | добавить origin в `backend/.env`, перезапустить API |
| Frontend не видит API | интеграция ещё не сделана | frontend работает на моке; см. [../frontend/integration.md](../frontend/integration.md) |
| Конфликт порта 3000 | одновременно `web` и `dev`/`prod` профиль | остановить лишний сервис или использовать `npm run dev` |
| MinerU не стартует | нет GPU/NVIDIA toolkit, не хватает памяти, долгий build | проверить `docker compose --profile mineru logs mineru`, драйверы, `shm_size` |
| Qdrant «не используется» | это ожидаемо | backend не подключает Qdrant; см. [services.md](services.md) |
| `curl` в PowerShell ведёт себя странно | алиас `Invoke-WebRequest` | использовать `curl.exe` |
| Windows + Docker dev hot reload не работает | нет polling | в compose задан `WATCHPACK_POLLING=true` |

---

## 8. Чек-лист «стек работает»

1. `docker compose ps` — `db`, `seaweedfs` healthy; `api` healthy.
2. `curl.exe http://localhost:8000/health` → `{"status":"ok",...}`.
3. `curl.exe "http://localhost:8000/api/v1/enterprises/acme/knowledge/documents"` →
   `200`, список (возможно пустой).
4. Загрузить `.md`/`.txt`/PDF → `201`.
5. `POST /documents/{id}/process` → `202`; дождаться `processed`.
6. `POST /search` → непустые `results`.
7. `POST /ask` с настроенным LLM → `200`; либо `insufficient: true`, если
   контекста нет.
8. Frontend на `:3000` открывается (в мок-режиме).

---

## Связанные документы

- [compose.md](compose.md)
- [services.md](services.md)
- [../backend/api-contract.md](../backend/api-contract.md)
- [../backend/configuration.md](../backend/configuration.md)
