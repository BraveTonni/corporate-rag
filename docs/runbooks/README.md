# Operations Runbooks

Step-by-step procedures for operating the corporate RAG stack (FastAPI `api`,
Next.js `web`, PostgreSQL `db`, SeaweedFS `seaweedfs`, Qdrant `qdrant`, optional
GPU MinerU `mineru`). All commands are cross-platform: POSIX sh and Windows
PowerShell 5.1 unless explicitly noted.

## Index

| Runbook | When to use |
| --- | --- |
| [deploy.md](deploy.md) | First-time setup, shipping a new version, updating images, schema notes (AUTO_CREATE_TABLES), verifying a deploy, rolling back a bad release, first production hardening. |
| [incident-response.md](incident-response.md) | Something is broken right now: `/health` failing, 5xx spikes, containers crash-looping, db/S3/Qdrant/LLM/MinerU failures, suspected breach. Triage, containment, escalation, postmortem. |
| [backup-restore.md](backup-restore.md) | Scheduled backups, snapshots before risky operations (upgrades, `just destroy`), and actual recovery of PostgreSQL, Qdrant, and SeaweedFS data. |
| [secrets-rotation.md](secrets-rotation.md) | A credential leaked, a key holder left, a provider key expired, or the routine rotation is due: POSTGRES_PASSWORD, S3_ACCESS_KEY/S3_SECRET_KEY, MINERU_API_KEY, LLM_API_KEY. |

## Conventions

- Run `just` recipes from the repository root (the `justfile` lives there).
  `just --list` shows every recipe.
- `docker compose` commands must run from the repository root so the root
  `compose.yaml` (which `include:`s `infra/`, `backend/`, `frontend/`) is picked
  up. Docker Compose v2.20+ is required.
- Values in `<ANGLE_BRACKETS>` are placeholders — replace them, or take the
  real value from `infra/.env`, `backend/.env`, or `frontend/.env`.
- Windows PowerShell 5.1 notes:
  - Use `curl.exe` where these docs say `curl` (bare `curl` is an alias for
    `Invoke-WebRequest` and does not accept curl flags).
  - Never redirect binary/SQL output with `>` into a file (PowerShell writes
    UTF-16); prefer `docker compose cp` or `tar`, both of which are used below.
  - `tar` ships with Windows 10+, so the archive commands work unchanged.

## Quick reference

```text
just bootstrap     # create missing .env files from .env.example
just up            # build + start the whole stack (detached)
just up-mineru     # also start the GPU MinerU profile
just ps            # container status
just logs [api]    # follow logs (all services or one)
just health        # curl the API /health endpoint
just down          # stop the stack, keep data
just destroy       # stop the stack and DELETE ALL DATA
```
