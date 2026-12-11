# 10. Подготовка ветки к merge с backend

Ветка `feat/rag-frontend` готова к пушу и слиянию с `backend`. Документ фиксирует состояние, порядок слияния и что проверить после.

---

## 1. Состояние ветки

| Параметр | Значение |
|---|---|
| Базовая ветка | `origin/backend` (коммит `2e1ef93`) — бэкенд уже реализован: FastAPI, MinerU, S3, BM25, DeepSeek |
| Рабочая ветка | `feat/rag-frontend` |
| Что меняет | только `frontend/**` и `.github/workflows/frontend.yml` |
| Что не трогает | `backend/**` — ноль изменений, конфликтов с бэкендом нет |
| Коммиты | Conventional Commits, логическая история: скаффолд → заметки/план → прототип → документация → строгие проверки → Docker |
| Проверки | `npm run check`, `npm run build`, браузерный смоук на production-сборке — зелёные |

Бэкенд в репозитории пока пустой (`backend/main.py` 0 байт), поэтому ветка — самодостаточный фронтенд-результат, который можно демонстрировать и вливать до появления API.

## 2. Перед пушем (выполнено)

```powershell
cd frontend
npm ci
npm run check      # typecheck + lint + format:check
npm run build
```

- [x] Нет незакоммиченных файлов и мусора (`.next`, `node_modules`, `.shots`, `.verify`, `AGENTS.md` в `.gitignore`).
- [x] `package.json` и `package-lock.json` согласованы, версии точные (без `^` для критичных пакетов).
- [x] CI-воркфлоу ссылается на `frontend/package-lock.json`.
- [x] Контракт API зафиксирован в `notes/06-backend-contract.md`.
- [x] Docker (prod/dev) — см. `notes/11-docker.md`.

## 3. Слияние

Ветка перебазирована на `origin/backend` (`2e1ef93`), поэтому слияние — **fast-forward**, без merge-коммита и конфликтов:

```powershell
git fetch origin
git switch backend
git pull --ff-only origin backend
git merge --ff-only feat/rag-frontend
git push origin backend
```

Либо через Pull Request: `feat/rag-frontend` → `backend`, ревью, «Merge pull request» (fast-forward, атомарные коммиты фронтенда сохраняются). После появления новых коммитов в `backend` повторить `git fetch origin && git rebase origin/backend` и перепрогнать `npm run check`.

Так как бэкенд-ветка — предок, конфликтов быть не должно. Потенциальные точки только если бэкенд позже добавит корневые файлы:

| Файл | Риск | Решение |
|---|---|---|
| `frontend/package.json`, `package-lock.json` | если бэкенд добавит скрипт/зависимость | перегенерировать lock: `git checkout --theirs package-lock.json && npm install`, затем `npm run check` |
| `frontend/tsconfig.json` | бэкенд не трогает, но если появится `next-env`-изменение | оставить наш строгий вариант, добавить новые `include` при необходимости |
| `.github/workflows/*` | могут появиться другие воркфлоу | файлы разные, конфликта нет |
| `backend/**` | мы не трогали | merge без изменений |

## 4. После слияния

1. `cd frontend && npm ci && npm run check && npm run build` — убедиться, что общий репозиторий собирается.
2. Подключить API по `notes/06-backend-contract.md`: заполнить `NEXT_PUBLIC_API_URL`, заменить тела в `lib/api.ts`, убрать seed из инициализации.
3. Прогнать демо-сценарий из `notes/08-compliance.md` §6 на общем стенде.
4. Docker: `docker build --target prod -t rag-frontend:prod .` и `docker compose --profile prod up` (команды в `notes/11-docker.md`).

## 5. Откат

- До слияния: `git switch backend && git reset --hard origin/backend`.
- После слияния: `git revert -m 1 <merge-commit>` — фронтенд уходит, бэкенд остаётся.
- Откат деплоя: образ тегируется по коммиту (`rag-frontend:<sha>`), прежний тег остаётся в реестре.

## 6. Что важно не потерять при слиянии

- `frontend/app/tokens.css` — единственный источник темы; не заменять дефолтами HeroUI.
- Строгий `tsconfig.json` и `eslint.config.mjs` — не ослаблять ради быстрых правок.
- `lib/api.ts` — единственная точка интеграции с бэкендом; не вызывать `fetch` из компонентов.
- `notes/06-backend-contract.md` — общий язык с бэкенд-командой; менять контракт только синхронно.

---

## 7. Статус на момент пуша

- Ветка `feat/rag-frontend` запушена в `origin`, HEAD `bc6c739`, remote tracking настроен.
- PR [#2](https://github.com/BraveTonni/hackaton/pull/2) создан: base — `backend`, состояние OPEN, `mergeable: MERGEABLE`. CI: `.github/workflows/frontend.yml`.
- Проверено: `origin/backend` — предок ветки, впереди 11 коммитов, позади 0 → слияние **fast-forward**, конфликтов нет.
- CI `.github/workflows/frontend.yml` на PR прогонит `npm ci`, typecheck, lint, format:check и build.
- Бэкенд в `origin/backend` уже реализован; фактический API и разрывы для интеграции — в [12-backend-integration.md](12-backend-integration.md).
- Docker-образы локально не собирались (Docker не установлен); сборка проверяется на машине с Docker Desktop по чек-листу [11-docker.md](11-docker.md).