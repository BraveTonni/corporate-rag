# Corporate RAG developer tasks — one justfile for Windows (PowerShell) and POSIX sh.
# Cross-platform: this file replaces scripts/up.sh and scripts/up.ps1 (both removed).
# Requirements: just (https://github.com/casey/just) and Docker Compose v2.20+
# (the root compose.yaml uses `include:` to assemble infra/, backend/, frontend/).
# Run `just` or `just --list` in the repository root to see every recipe.

set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
set dotenv-load := false

# =============================================================================
# Stack lifecycle (Docker Compose, run from the repository root)
# =============================================================================

# Create missing infra/.env, backend/.env, frontend/.env from .env.example (never overwrites).
[linux]
[macos]
@bootstrap: (_env-unix "infra/.env") (_env-unix "backend/.env") (_env-unix "frontend/.env")

# Create missing infra/.env, backend/.env, frontend/.env from .env.example (never overwrites).
[windows]
@bootstrap: (_env-windows "infra/.env") (_env-windows "backend/.env") (_env-windows "frontend/.env")

# Build images and start the whole stack in the background (db, s3, qdrant, api, web).
@up: bootstrap
    docker compose up -d --build

# Start the stack plus the GPU-backed MinerU parser (docker compose --profile mineru).
@up-mineru: bootstrap
    docker compose --profile mineru up -d --build

# Stop the stack; containers are removed but all data (volumes, bind mounts) is kept.
@down:
    docker compose down

# Stop the stack and DELETE ALL DATA (Postgres, SeaweedFS, Qdrant volumes).
@destroy:
    docker compose down -v --remove-orphans

# Show container status and health for every service.
@ps:
    docker compose ps

# Follow logs (last 150 lines first); pass a service to filter, e.g. `just logs api`.
@logs service="":
    docker compose logs -f --tail=150 {{service}}

# Check the API health endpoint (expects HTTP 200 and a JSON body).
[linux]
[macos]
@health:
    curl -fsS http://localhost:8000/health

# Check the API health endpoint (curl.exe: bare `curl` is a PowerShell 5.1 alias).
[windows]
@health:
    curl.exe -fsS http://localhost:8000/health

# =============================================================================
# Backend quality gates and data seeding (uv, targets backend/)
# =============================================================================

# Lint backend code with ruff.
@backend-lint:
    uv run --directory backend ruff check .

# Format backend code with ruff (writes in place).
@backend-format:
    uv run --directory backend ruff format .

# Type-check backend code with pyright (strict mode).
@backend-typecheck:
    uv run --directory backend pyright

# Run backend tests with coverage; fails below 100% line coverage.
@backend-test:
    uv run --directory backend pytest --cov=app --cov-report=term-missing --cov-fail-under=100

# Import the demo corpus into the running API (default http://localhost:8000).
@seed:
    uv run --directory backend python scripts/seed_corpus.py

# =============================================================================
# Frontend quality gates (npm, targets frontend/)
# =============================================================================

# Install exact frontend dependencies from package-lock.json (npm ci).
@frontend-install:
    npm --prefix frontend ci

# Lint frontend code with eslint.
@frontend-lint:
    npm --prefix frontend run lint

# Format frontend code with prettier (writes in place).
@frontend-format:
    npm --prefix frontend run format

# Type-check frontend code with tsc --noEmit.
@frontend-typecheck:
    npm --prefix frontend run typecheck

# Build the frontend production bundle (next build).
@frontend-build:
    npm --prefix frontend run build

# =============================================================================
# Aggregate targets
# =============================================================================

# Format backend (ruff) and frontend (prettier) code in one go.
@format: backend-format frontend-format

# Run all quality gates: backend lint, typecheck, tests; frontend lint, typecheck, build.
@check: backend-lint backend-typecheck backend-test frontend-install frontend-lint frontend-typecheck frontend-build

# =============================================================================
# Private per-OS bootstrap helpers (invoked via `bootstrap`, not meant for direct use)
# =============================================================================

[private]
[linux]
[macos]
@_env-unix target:
    if test -f "{{target}}"; then echo "[env] {{target}} already exists (kept as is)"; else cp "{{target}}.example" "{{target}}"; echo "[env] created {{target}} from {{target}}.example"; fi

[private]
[windows]
@_env-windows target:
    if (Test-Path "{{target}}") { Write-Host "[env] {{target}} already exists (kept as is)" } else { Copy-Item "{{target}}.example" "{{target}}"; Write-Host "[env] created {{target}} from {{target}}.example" }
