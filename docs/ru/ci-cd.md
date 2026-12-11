[English](../en/ci-cd.md) | Русский

# CI/CD

В репозитории два GitHub Actions workflow и конфигурация Dependabot. Документ
описывает их по файлам `.github/`. **Фактический результат последних запусков в
GitHub Actions не проверялся** в рамках этой документации: ниже — что настроено,
а не утверждение, что CI зелёный.

- [`.github/workflows/backend-ci.yml`](../../.github/workflows/backend-ci.yml)
- [`.github/workflows/frontend.yml`](../../.github/workflows/frontend.yml)
- [`.github/dependabot.yml`](../../.github/dependabot.yml)

---

## 1. Ветки и триггеры

| Ветка | Роль | Что запускает |
| --- | --- | --- |
| `main` | основная | push в `main` (с path-фильтрами) → backend CI; frontend CI |
| `backend` | рабочая ветка backend | push в `backend` → backend CI (path-фильтры) |
| `docs` | документация | **CI не запускается**: `docs/**` нет в path-фильтрах |
| feature-ветки | разработка | PR с изменениями в отслеживаемых путях → соответствующий CI |

Важно: path-фильтры обоих workflow **не включают** `docs/**`. Изменения только
в документации не запускают ни backend CI, ни frontend CI. Проверку ссылок и
Markdown нужно делать локально/отдельным job (сейчас её нет).

---

## 2. Backend CI

Файл: `.github/workflows/backend-ci.yml`.

**Триггеры:**

```yaml
on:
  push:
    branches: [main, backend]
    paths: [backend/**, frontend/**, infra/**, compose.yaml,
            .github/workflows/backend-ci.yml, .github/dependabot.yml]
  pull_request:
    paths: [backend/**, frontend/**, infra/**, compose.yaml,
            .github/workflows/backend-ci.yml, .github/dependabot.yml]
  workflow_dispatch:
```

- push отслеживается только для `main` и `backend`;
- PR — для любых веток, но только при изменении перечисленных путей;
- `workflow_dispatch` — ручной запуск.

**Права:** `contents: read`. **Concurrency:** `backend-ci-${{ github.workflow }}-${{
github.ref }}`, `cancel-in-progress: true`.

### 2.1 Job `quality` — «Lint and tests»

- `runs-on: ubuntu-latest`, `timeout-minutes: 15`;
- `working-directory: backend`;
- шаги:
  1. `actions/checkout@v7.0.1`;
  2. `astral-sh/setup-uv@v10.4.2`, `version: "0.12.5"`, `python-version: "3.13"`,
     кэш по `backend/uv.lock`;
  3. `uv sync --frozen`;
  4. `uv run ruff check .`;
  5. `uv run ruff format --check .`;
  6. `uv run pyright`;
  7. `uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=100`.

Любая ненулевая команда валит job. Это гейт качества backend: линт, формат,
типы (strict для `app`), тесты.

### 2.2 Job `docker` — «Docker build and Trivy»

`needs: quality` — запускается только после зелёного `quality`;
`timeout-minutes: 30`.

Шаги:

1. `actions/checkout@v7.0.1`;
2. `docker/setup-buildx-action@v4.4.1`;
3. **Validate Docker Compose**:
   - копирует `infra/.env.example` → `infra/.env`,
     `backend/.env.example` → `backend/.env`,
     `frontend/.env.example` → `frontend/.env`;
   - `docker compose -f compose.yaml config`;
   - `docker compose -f compose.yaml --profile mineru config`;
4. **Build API image**: `docker/build-push-action@v7.4.0`, context `backend`,
   Dockerfile `backend/Dockerfile`, `load: true`, `push: false`,
   tag `hackathon-backend:ci`, кэш GitHub Actions;
5. **Trivy image scan**: `aquasecurity/trivy-action@v0.36.0`, образ
   `hackathon-backend:ci`, формат `table`, `exit-code: "1"`,
   `ignore-unfixed: "true"`, `vuln-type: "os,library"`,
   `severity: "CRITICAL,HIGH"` — **уязвимости с фиксом валят job**;
6. **Trivy config scan**: `scan-type: config`, `scan-ref: .`, severity
   `CRITICAL,HIGH`, `exit-code: "0"` — конфигурационный скан **только
   отчитывается** и не валит job.

Замечания:

- Образ API собирается, но **не публикуется** (`push: false`).
- Compose проверяется с env-примерами, а не с реальными секретами.
- MinerU-образ не собирается в CI (только проверяется compose-конфиг с
  профилем).
- Frontend-образ в backend CI не собирается.
- `exit-code: 0` у config-скана означает, что найденные проблемы конфигурации
  не блокируют merge; это осознанная настройка, а не гарантия отсутствия
  проблем.

---

## 3. Frontend CI

Файл: `.github/workflows/frontend.yml`.

**Триггеры:**

```yaml
on:
  push:
    paths: [frontend/**, .github/workflows/frontend.yml]
  pull_request:
    paths: [frontend/**]
```

- push — для любых веток при изменениях в `frontend/**`;
- PR — при изменениях в `frontend/**`;
- `workflow_dispatch` отсутствует.

**Job `check`:**

- `runs-on: ubuntu-latest`, `working-directory: frontend`;
- `actions/checkout@v4`, `actions/setup-node@v4` с Node 22 и npm-кэшем по
  `frontend/package-lock.json`;
- шаги: `npm ci` → `npm run typecheck` → `npm run lint` →
  `npm run format:check` → `npm run build`.

Это гейт frontend: типы, ESLint, Prettier, production-сборка. Тестов frontend
нет (нет test-скрипта).

---

## 4. Dependabot

Файл: `.github/dependabot.yml`. Все обновления:

- `target-branch: main` — PR целятся в `main` (не в `backend`/`docs`);
- `schedule`: weekly, Monday, `06:00`, timezone `Etc/UTC`;
- `open-pull-requests-limit`: 5 для uv/npm, 3 для остальных;
- группы (один PR на группу);
- labels: `dependencies` + профильный (`backend`, `frontend`, `docker`, `ci`);
- commit prefix: `chore(deps)` (для GitHub Actions — `chore(ci)`).

| # | Ecosystem | Directory | Group | Лимит |
| --- | --- | --- | --- | --- |
| 1 | `uv` | `/backend` | `backend-python` | 5 |
| 2 | `docker` | `/backend` | `backend-docker` | 3 |
| 3 | `docker` | `/infra/mineru` | `mineru-docker` | 3 |
| 4 | `docker-compose` | `/infra` | `infra-images` | 3 |
| 5 | `github-actions` | `/` | `github-actions` | 3 |
| 6 | `npm` | `/frontend` | `frontend-npm` | 5 |
| 7 | `docker` | `/frontend` | `frontend-docker` | 3 |
| 8 | `docker-compose` | `/frontend` | `frontend-compose` | 3 |

Смысл: обновления приходят отдельными PR в `main`; CI на PR (path-фильтры)
проверяет затронутый модуль. Автоматического merge нет — нужен ревью и зелёный
CI.

Риски: обновление мажорных версий (Next, FastAPI, PostgreSQL, vLLM/MinerU)
может требовать ручной адаптации; compose-обновления могут менять имена
образов/теги, на которые ссылаются env-файлы.

---

## 5. Чего в CI нет

| Чего нет | Следствие |
| --- | --- |
| Деплоя (backend/frontend) | CI только проверяет, ничего не публикует |
| Публикации Docker-образов | образы остаются локальными/в кэше |
| Интеграционных тестов с реальными PostgreSQL/MinerU/LLM | проверяются только моки/unit |
| Проверки Markdown-ссылок | docs могут содержать битые ссылки |
| Линта/тестов frontend | только typecheck/lint/format/build |
| CodeQL/SAST | нет |
| Проверки `docs/**` | docs-only PR не запускает CI |
| E2E frontend ↔ backend | нет (интеграция ещё не сделана) |

---

## 6. Локальный эквивалент CI

Backend:

```powershell
cd backend
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=100
```

Frontend:

```powershell
cd frontend
npm ci
npm run typecheck
npm run lint
npm run format:check
npm run build
```

Compose-валидация:

```powershell
Copy-Item infra/.env.example infra/.env -Force
Copy-Item backend/.env.example backend/.env -Force
Copy-Item frontend/.env.example frontend/.env -Force
docker compose -f compose.yaml config > $null
docker compose -f compose.yaml --profile mineru config > $null
```

---

## 7. Требует уточнения

- Статус последних запусков workflow в GitHub Actions не подтверждён; не
  утверждается, что CI проходит.
- Причина, по которой `docs/**` не добавлен в path-фильтры, неизвестна; это
  означает отсутствие CI-проверки документации.
- `target-branch: main` для Dependabot означает, что обновления не приходят в
  `backend`/`docs` автоматически.
- Trivy config-скан с `exit-code: 0` не является гейтом; если нужен гейт,
  значение нужно менять осознанно.
- Версии actions зафиксированы (v7/v10/v4 и т.д.); обновляются Dependabot.

---

## Связанные документы

- [README.md](README.md)
- [backend/testing.md](backend/testing.md)
- [infrastructure/compose.md](infrastructure/compose.md)
