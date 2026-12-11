#!/usr/bin/env sh
# One-command start for the corporate RAG stack (Linux, macOS, WSL, Git Bash).
# Creates the missing per-module .env files from the committed .env.example
# templates (existing files are never overwritten), then runs
# `docker compose up --build` from the repository root.
#
# Usage: sh scripts/up.sh [--mineru] [--no-build]
#   --mineru    also start the GPU-backed MinerU service
#               (docker compose --profile mineru)
#   --no-build  run `docker compose up` without --build
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PROFILE=""
BUILD="--build"

for arg in "$@"; do
    case "$arg" in
        --mineru) PROFILE="--profile mineru" ;;
        --no-build) BUILD="" ;;
        -h|--help)
            echo "Usage: sh scripts/up.sh [--mineru] [--no-build]"
            exit 0
            ;;
        *)
            echo "Unknown argument: $arg" >&2
            echo "Usage: sh scripts/up.sh [--mineru] [--no-build]" >&2
            exit 2
            ;;
    esac
done

echo "[1/3] Checking Docker..."
if ! command -v docker >/dev/null 2>&1; then
    echo "ERROR: docker is not installed or not on PATH." >&2
    echo "Install Docker Engine with Compose v2 (Linux) or Docker Desktop (macOS/Windows)." >&2
    exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
    echo "ERROR: 'docker compose' is unavailable." >&2
    echo "Docker Compose v2.20+ is required because the root compose.yaml uses include." >&2
    exit 1
fi

copy_env() {
    target="$ROOT/$1"
    if [ -f "$target" ]; then
        echo "[env] $1 already exists (kept as is)"
    else
        cp "$target.example" "$target"
        echo "[env] created $1 from $1.example"
    fi
}

echo "[2/3] Preparing env files..."
copy_env infra/.env
copy_env backend/.env
copy_env frontend/.env

if ! grep -Eq '^[[:space:]]*LLM_API_KEY[[:space:]]*=[[:space:]]*[^[:space:]]' "$ROOT/backend/.env"; then
    echo "[warn] LLM_API_KEY is empty in backend/.env." >&2
    echo "[warn] Upload and search work; POST /ask returns 502 until the key is set." >&2
fi

echo "[3/3] Starting the stack..."
cd "$ROOT"
# Word splitting is intentional: PROFILE/BUILD expand to zero or more arguments.
# shellcheck disable=SC2086
if [ -n "$PROFILE" ]; then
    exec docker compose -f compose.yaml $PROFILE up $BUILD
fi
# shellcheck disable=SC2086
exec docker compose -f compose.yaml up $BUILD
