English | [Русский](../ru/ci-cd.md)

# CI/CD

The repository has two GitHub Actions workflows and a Dependabot
configuration. This document describes them from the `.github/` files. **The
actual result of recent GitHub Actions runs was not verified** as part of this
documentation: below is what is configured, not a claim that CI is green.

- [`.github/workflows/backend-ci.yml`](../../.github/workflows/backend-ci.yml)
- [`.github/workflows/frontend.yml`](../../.github/workflows/frontend.yml)
- [`.github/dependabot.yml`](../../.github/dependabot.yml)

---

## 1. Branches and triggers

| Branch | Role | What it runs |
| --- | --- | --- |
| `main` | primary | push to `main` (with path filters) → backend CI; frontend CI |
| `backend` | backend working branch | push to `backend` → backend CI (path filters) |
| `docs` | documentation | **CI does not run**: `docs/**` is not in the path filters |
| feature branches | development | PR with changes in tracked paths → the corresponding CI |

Important: the path filters of both workflows **do not include** `docs/**`.
Documentation-only changes run neither backend CI nor frontend CI. Link and
Markdown checks must be done locally / as a separate job (currently none).

---

## 2. Backend CI

File: `.github/workflows/backend-ci.yml`.

**Triggers:**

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

- push is tracked only for `main` and `backend`;
- PRs — from any branch, but only when the listed paths change;
- `workflow_dispatch` — manual run.

**Permissions:** `contents: read`. **Concurrency:**
`backend-ci-${{ github.workflow }}-${{ github.ref }}`, `cancel-in-progress: true`.

### 2.1 Job `quality` — "Lint and tests"

- `runs-on: ubuntu-latest`, `timeout-minutes: 15`;
- `working-directory: backend`;
- steps:
  1. `actions/checkout@v7.0.1`;
  2. `astral-sh/setup-uv@v10.4.2`, `version: "0.12.5"`, `python-version: "3.13"`,
     cache keyed on `backend/uv.lock`;
  3. `uv sync --frozen`;
  4. `uv run ruff check .`;
  5. `uv run ruff format --check .`;
  6. `uv run pyright`;
  7. `uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=100`.

Any non-zero command fails the job. This is the backend quality gate: lint,
format, types (strict for `app`), tests.

### 2.2 Job `docker` — "Docker build and Trivy"

`needs: quality` — runs only after a green `quality`; `timeout-minutes: 30`.

Steps:

1. `actions/checkout@v7.0.1`;
2. `docker/setup-buildx-action@v4.4.1`;
3. **Validate Docker Compose**:
   - copies `infra/.env.example` → `infra/.env`,
     `backend/.env.example` → `backend/.env`,
     `frontend/.env.example` → `frontend/.env`;
   - `docker compose -f compose.yaml config`;
   - `docker compose -f compose.yaml --profile mineru config`;
4. **Build API image**: `docker/build-push-action@v7.4.0`, context `backend`,
   Dockerfile `backend/Dockerfile`, `load: true`, `push: false`,
   tag `hackathon-backend:ci`, GitHub Actions cache;
5. **Trivy image scan**: `aquasecurity/trivy-action@v0.36.0`, image
   `hackathon-backend:ci`, format `table`, `exit-code: "1"`,
   `ignore-unfixed: "true"`, `vuln-type: "os,library"`,
   `severity: "CRITICAL,HIGH"` — **fixable vulnerabilities fail the job**;
6. **Trivy config scan**: `scan-type: config`, `scan-ref: .`, severity
   `CRITICAL,HIGH`, `exit-code: "0"` — the configuration scan **only reports**
   and does not fail the job.

Notes:

- The API image is built but **not published** (`push: false`).
- Compose is validated with env examples, not real secrets.
- The MinerU image is not built in CI (only the compose config with the profile
  is validated).
- The frontend image is not built in backend CI.
- `exit-code: 0` for the config scan means found configuration issues do not
  block merges; this is a deliberate setting, not a guarantee of no issues.

---

## 3. Frontend CI

File: `.github/workflows/frontend.yml`.

**Triggers:**

```yaml
on:
  push:
    paths: [frontend/**, .github/workflows/frontend.yml]
  pull_request:
    paths: [frontend/**]
```

- push — from any branch, on changes in `frontend/**`;
- PR — on changes in `frontend/**`;
- `workflow_dispatch` is absent.

**Job `check`:**

- `runs-on: ubuntu-latest`, `working-directory: frontend`;
- `actions/checkout@v4`, `actions/setup-node@v4` with Node 22 and npm cache
  keyed on `frontend/package-lock.json`;
- steps: `npm ci` → `npm run typecheck` → `npm run lint` →
  `npm run format:check` → `npm run build`.

This is the frontend gate: types, ESLint, Prettier, production build. There are
no frontend tests (no test script).

---

## 4. Dependabot

File: `.github/dependabot.yml`. All updates:

- `target-branch: main` — PRs target `main` (not `backend`/`docs`);
- `schedule`: weekly, Monday, `06:00`, timezone `Etc/UTC`;
- `open-pull-requests-limit`: 5 for uv/npm, 3 for the rest;
- groups (one PR per group);
- labels: `dependencies` + the domain label (`backend`, `frontend`, `docker`, `ci`);
- commit prefix: `chore(deps)` (for GitHub Actions — `chore(ci)`).

| # | Ecosystem | Directory | Group | Limit |
| --- | --- | --- | --- | --- |
| 1 | `uv` | `/backend` | `backend-python` | 5 |
| 2 | `docker` | `/backend` | `backend-docker` | 3 |
| 3 | `docker` | `/infra/mineru` | `mineru-docker` | 3 |
| 4 | `docker-compose` | `/infra` | `infra-images` | 3 |
| 5 | `github-actions` | `/` | `github-actions` | 3 |
| 6 | `npm` | `/frontend` | `frontend-npm` | 5 |
| 7 | `docker` | `/frontend` | `frontend-docker` | 3 |
| 8 | `docker-compose` | `/frontend` | `frontend-compose` | 3 |

Meaning: updates arrive as separate PRs into `main`; CI on the PR (path
filters) checks the affected module. No auto-merge — review and green CI are
required.

Risks: major version updates (Next, FastAPI, PostgreSQL, vLLM/MinerU) may
require manual adaptation; compose updates may change image names/tags that env
files reference.

---

## 5. What CI lacks

| Missing | Consequence |
| --- | --- |
| Deployment (backend/frontend) | CI only checks, publishes nothing |
| Docker image publishing | images stay local / in cache |
| Integration tests with real PostgreSQL/MinerU/LLM | only mocks/unit are verified |
| Markdown link checking | docs may contain broken links |
| Frontend lint/tests | only typecheck/lint/format/build |
| CodeQL/SAST | none |
| `docs/**` checks | docs-only PRs run no CI |
| E2E frontend ↔ backend | none (integration not yet done) |

---

## 6. Local equivalent of CI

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

Compose validation:

```powershell
Copy-Item infra/.env.example infra/.env -Force
Copy-Item backend/.env.example backend/.env -Force
Copy-Item frontend/.env.example frontend/.env -Force
docker compose -f compose.yaml config > $null
docker compose -f compose.yaml --profile mineru config > $null
```

---

## 7. Needs clarification

- The status of the latest workflow runs in GitHub Actions is not confirmed; no
  claim is made that CI passes.
- The reason `docs/**` is not in the path filters is unknown; it means no CI
  check of the documentation.
- `target-branch: main` for Dependabot means updates do not arrive into
  `backend`/`docs` automatically.
- Trivy config scan with `exit-code: 0` is not a gate; if a gate is needed, the
  value must be changed deliberately.
- Action versions are pinned (v7/v10/v4 etc.); Dependabot updates them.

---

## Related documents

- [README.md](README.md)
- [backend/testing.md](backend/testing.md)
- [infrastructure/compose.md](infrastructure/compose.md)
