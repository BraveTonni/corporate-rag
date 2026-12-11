# Runbook: Backup & Restore

How to back up and restore every stateful component of the corporate RAG
stack: PostgreSQL, Qdrant, and SeaweedFS object storage, plus the uploaded
knowledge files and configuration.

## Trigger

- Scheduled backups (daily PostgreSQL, weekly object/vector stores).
- Before any risky operation: infra image upgrade, `just destroy`, host
  migration, schema experiments.
- Recovery: a component lost data (see [incident-response.md](incident-response.md)).

## Prerequisites

- Run commands from the repository root (root `compose.yaml` with `include:`).
- For online (hot) backups the stack must be running; for cold copies stop the
  relevant service first.
- Values below use the committed defaults from `infra/.env.example` — replace
  with your real ones: `POSTGRES_USER` (`postgres`), `POSTGRES_DB`
  (`hackathon`), `QDRANT_API_KEY` (`qdrant-dev-secret`), `S3_*`.
- A `backups/` directory with enough free disk space
  (`mkdir backups` works in POSIX sh and PowerShell).

### What lives where

| Data | Service | Location on host | Backup method |
| --- | --- | --- | --- |
| Relational data (documents, chunks metadata, enterprises, users) | `db` (PostgreSQL) | bind mount `infra/db/data/pgdata` | `pg_dump` logical dump (preferred) |
| Original uploaded files | `api` | bind mount `backend/knowledge` | plain file copy |
| S3 objects (parsed results) | `seaweedfs` | bind mount `infra/seaweedfs/data` | cold archive via `tar` |
| Vector index | `qdrant` | bind mount `infra/qdrant/data` | snapshot API on `:6333` or cold archive |
| Configuration & secrets | — | `infra/.env`, `backend/.env`, `frontend/.env` | secure file copy (store encrypted) |

## Steps

### 1. Back up PostgreSQL (logical dump, hot)

Use `docker compose cp` instead of shell redirection — it works identically in
POSIX sh and PowerShell (PowerShell `>` would re-encode the dump as UTF-16).

```sh
mkdir backups
docker compose exec db pg_dump -U postgres -d hackathon --clean --if-exists -f /tmp/rag-pg-backup.sql
docker compose cp db:/tmp/rag-pg-backup.sql backups/rag-pg-$(date +%Y%m%d).sql
docker compose exec db rm /tmp/rag-pg-backup.sql
```

(`date +%Y%m%d` is POSIX; on Windows PowerShell use any literal name, e.g.
`backups/rag-pg-20261211.sql`.)

`--clean --if-exists` makes the dump restorable into a database that already
contains tables.

### 2. Restore PostgreSQL

```sh
docker compose stop api                 # stop writers first
docker compose cp backups/rag-pg-20261211.sql db:/tmp/restore.sql
docker compose exec db psql -U postgres -d hackathon -f /tmp/restore.sql
docker compose exec db rm /tmp/restore.sql
docker compose start api
```

- Restoring into a fresh cluster: start `db` first (`docker compose up -d db`);
  `POSTGRES_DB=hackathon` is created automatically on first initialization.
- Test-restore (recommended monthly):

  ```sh
  docker compose exec db createdb -U postgres hackathon_restore
  docker compose exec db psql -U postgres -d hackathon_restore -f /tmp/restore.sql
  docker compose exec db psql -U postgres -d hackathon_restore -c "SELECT count(*) FROM pg_tables;"
  docker compose exec db dropdb -U postgres --if-exists hackathon_restore
  ```

### 3. Back up Qdrant (snapshot API on :6333)

List collections, snapshot each one, download the snapshot. On Windows
PowerShell use `curl.exe` for all of these.

```sh
curl -fsS -H "api-key: <QDRANT_API_KEY>" http://localhost:6333/collections
curl -fsS -X POST -H "api-key: <QDRANT_API_KEY>" http://localhost:6333/collections/<collection>/snapshots
curl -fsS -H "api-key: <QDRANT_API_KEY>" http://localhost:6333/collections/<collection>/snapshots   # get the snapshot file name
curl -fsS -o "backups/<collection>-$(date +%Y%m%d).snapshot" -H "api-key: <QDRANT_API_KEY>" "http://localhost:6333/collections/<collection>/snapshots/<snapshot-file-name>"
```

Restore a collection from a snapshot file:

```sh
curl -fsS -X POST -H "api-key: <QDRANT_API_KEY>" -H "Content-Type: application/octet-stream" \
  --data-binary "@backups/<collection>-20261211.snapshot" \
  "http://localhost:6333/collections/<collection>/snapshots/upload?priority=snapshot"
```

Fallback (if Qdrant is stopped anyway): cold-copy the data dir — see step 4.

### 4. Back up SeaweedFS (and cold Qdrant) with tar

SeaweedFS has no online export API in this setup (`weed mini` with data dir
`infra/seaweedfs/data`), so take a cold archive. `tar` works in POSIX sh and
ships with Windows 10+ (bsdtar), so the same command runs everywhere:

```sh
docker compose stop api                    # no writers
tar -czf backups/seaweedfs-data-20261211.tgz -C infra seaweedfs/data
docker compose start api
```

Cold backup of Qdrant (alternative to step 3, or for migration):

```sh
docker compose stop qdrant
tar -czf backups/qdrant-data-20261211.tgz -C infra qdrant/data
docker compose start qdrant
```

Cold backup of the raw PostgreSQL data dir (alternative to step 1; requires
`db` stopped and is host/version-specific — prefer the logical dump):

```sh
docker compose stop db
tar -czf backups/pgdata-20261211.tgz -C infra db/data
docker compose start db
```

Restore a cold archive: stop the service, delete/rename the existing data
dir, extract the archive back into place, start the service.

### 5. Back up knowledge files and configuration

```sh
tar -czf backups/knowledge-20261211.tgz backend/knowledge
```

Copy `infra/.env`, `backend/.env`, `frontend/.env` into secure (encrypted)
storage — without them a restore cannot reconnect credentials.

### 6. What to back up on a schedule

| Frequency | Item | Method |
| --- | --- | --- |
| Daily | PostgreSQL logical dump (step 1) + `backend/knowledge` (step 5) | cron (POSIX) / Task Scheduler (Windows) |
| Weekly | SeaweedFS data archive + Qdrant snapshots (steps 3–4) | same scheduler, off-peak |
| Weekly | `.env` files to encrypted offsite storage (step 5) | same scheduler |
| Monthly | Test-restore of the newest PostgreSQL dump (step 2) | manual or scheduled |

Retention suggestion: keep 30 daily, 12 monthly dumps; copy everything offsite
(e.g. Cloudflare R2 / any S3-compatible storage) — a backup only on the same
host does not survive host loss. Alert when the scheduled job exits non-zero.

## Verification

- Dump files exist, are non-empty, and grow/shrink plausibly between runs.
- Monthly test-restore returns a sane table count (step 2).
- After a Qdrant snapshot restore: collection point counts match
  (`curl -fsS -H "api-key: <QDRANT_API_KEY>" http://localhost:6333/collections/<collection>`).
- After a full recovery drill: `just up`, `just health` → 200, upload + ask
  flow works.

## Rollback

- A failed restore leaves the database inconsistent: stop `api`, re-run
  `psql -f` with the previous known-good dump (that is why `--clean --if-exists`
  dumps are kept for several generations), then start `api`.
- If a restore attempt is abandoned entirely: `docker compose down`, delete
  `infra/db/data`, `docker compose up -d db` to re-initialize an empty
  cluster, then restore again.
