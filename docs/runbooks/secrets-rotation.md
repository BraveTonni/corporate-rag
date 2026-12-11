# Runbook: Secrets Rotation

How to rotate every credential the corporate RAG stack uses: where each secret
lives, which services consume it, and how to apply it with the smallest
possible disruption.

## Trigger

- A secret may have leaked (committed to git, pasted in a chat, left in logs).
- A key holder left the team or lost a device.
- The provider (DeepSeek, MinerU) revoked or expired the key.
- Routine rotation (recommend: every 90 days) or after an incident
  (see [incident-response.md](incident-response.md)).

## Prerequisites

- Access to the host with Docker privileges and to the env files.
- Repository root as working directory (root `compose.yaml` with `include:`).
- New secret values ready (generate with a password manager; avoid characters
  that break dotenv/URL parsing such as spaces, quotes, or unescaped `:` `@`
  in `POSTGRES_PASSWORD` — it is interpolated into `DATABASE_URL`).

### Secret inventory

| Secret | Lives in | Consumed by (service) | Apply with |
| --- | --- | --- | --- |
| `POSTGRES_PASSWORD` | `infra/.env` | `db`, `api` (`DATABASE_URL`) | `ALTER ROLE` + recreate `db`, `api` |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | `infra/.env` | `seaweedfs`, `api` | recreate `seaweedfs`, `api` |
| `QDRANT_API_KEY` | `infra/.env` | `qdrant` | recreate `qdrant` |
| `MINERU_API_KEY` | `backend/.env` | `api` | recreate `api` |
| `LLM_API_KEY` (DeepSeek) | `backend/.env` | `api` | recreate `api` |

Note: `backend/compose.yaml` interpolates the shared values
(`POSTGRES_*`, `S3_*`) from `infra/.env` via the root orchestrator, so secrets
must be changed in `infra/.env`, not duplicated in `backend/.env`.

## Steps

### 1. POSTGRES_PASSWORD

The `POSTGRES_PASSWORD` env value only applies when PostgreSQL initializes an
**empty** data directory, so change it inside the running database first,
then in the env file, then recreate consumers.

1. Change the password inside PostgreSQL:

   ```sh
   docker compose exec db psql -U postgres -d hackathon -c "ALTER ROLE postgres WITH PASSWORD '<NEW_PASSWORD>';"
   ```

   Existing connections stay valid; new ones need the new password.

2. Update `POSTGRES_PASSWORD` in `infra/.env`.
3. Recreate the API (it reconnects with the new password) and the db container
   so its environment matches:

   ```sh
   docker compose up -d --force-recreate db api
   ```

### 2. S3_ACCESS_KEY / S3_SECRET_KEY

SeaweedFS reads its S3 credentials from environment variables at startup
(`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` are set from
`S3_ACCESS_KEY` / `S3_SECRET_KEY` in `infra/.env`); there is no in-place key
store, so the rotation is a coordinated restart.

1. Update `S3_ACCESS_KEY` and `S3_SECRET_KEY` in `infra/.env`.
2. Recreate storage and API together:

   ```sh
   docker compose up -d --force-recreate seaweedfs api
   ```

3. Object data is untouched (bind mount `infra/seaweedfs/data`); only the
   credentials change.

### 3. MINERU_API_KEY

1. Update `MINERU_API_KEY` in `backend/.env`.
2. Recreate the only consumer:

   ```sh
   docker compose up -d --force-recreate api
   ```

### 4. LLM_API_KEY (DeepSeek)

1. Update `LLM_API_KEY` in `backend/.env` (`LLM_BASE_URL` stays
   `https://api.deepseek.com/v1` unless the provider endpoint changed).
2. Recreate the only consumer:

   ```sh
   docker compose up -d --force-recreate api
   ```

### 5. QDRANT_API_KEY (bonus, same pattern)

1. Update `QDRANT_API_KEY` in `infra/.env`, then
   `docker compose up -d --force-recreate qdrant` (the API currently stores the
   key only if/when it talks to Qdrant — check `backend/.env` consumers before
   rotating in production).

### Zero-downtime notes

- Every "recreate" is a container replacement: expect a few seconds of 5xx/
  connection errors for that service while it restarts. Do rotations in a
  low-traffic window.
- Order matters: change the credential at the provider/database first (step
  1.1 for Postgres, provider console for DeepSeek/MinerU keys), then in the
  env file, then recreate. Old in-flight requests finish during the graceful
  stop (`api` runs with `init: true`, SIGTERM is handled).
- Keep the old value in the password manager until verification passes, so a
  revert is one edit + one recreate.
- A single `api` replica is a hard stop-the-world for API traffic during its
  own recreate; the `web` frontend keeps serving static content meanwhile.

## Verification

```sh
just health                          # HTTP 200 after api recreation
just ps                              # recreated services healthy
docker compose exec db psql -U postgres -d hackathon -c "SELECT 1;"   # Postgres login works
```

Functional checks: upload a small document (S3 path), ask a question via
`POST /api/v1/ask` (LLM path), upload a PDF if MinerU is profiled in
(MinerU path).

## Rollback

- Revert the changed line(s) in `infra/.env` / `backend/.env`, re-run the
  matching `docker compose up -d --force-recreate <services>` command.
- For Postgres, if the `ALTER ROLE` was applied but the new password must be
  abandoned, `ALTER ROLE` back to the previous value (or rotate again to a
  fresh one) — do not rely on the env value, it does not change an existing
  data directory.
- If DeepSeek/MinerU rejects the old key after rollback, the only fix forward
  is completing the rotation.
