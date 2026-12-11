# PostgreSQL

`data/pgdata/` — данные PostgreSQL, создаются контейнером и не коммитятся.
`data/.gitkeep` сохраняет структуру каталога в git.
`init/` — SQL-файлы, выполняемые официальным entrypoint PostgreSQL только при
первой инициализации пустого кластера.

Схема приложения (`knowledge_documents`, `knowledge_chunks`) создаётся самим
backend при старте, если `AUTO_CREATE_TABLES=true`. Для production стоит
перейти на Alembic.

## Сброс базы

Если первый старт прервали (Ctrl+C, перезапуск Docker Desktop), `data/pgdata/`
остаётся полуинициализированным: `PG_VERSION` уже есть, поэтому entrypoint при
следующем старте пишет `Skipping initialization`, а базы `hackathon` и нужных
записей `pg_hba.conf` нет. Симптомы: `db` unhealthy, `api` падает с
`no pg_hba.conf entry` или `database "hackathon" does not exist`. Лечится только
полным сбросом каталога данных:

```powershell
cd infra
docker compose down
Remove-Item -Recurse -Force .\db\data\pgdata
docker compose up --build
```

Удаление `db/data/pgdata` необратимо. Перед сбросом сделайте дамп:

```powershell
docker compose exec -T db pg_dump -U postgres -d hackathon > db\backup.sql
```
