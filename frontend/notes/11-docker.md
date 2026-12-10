# 11. Контейнеризация фронтенда

Один `Dockerfile` с двумя целями (`dev` и `prod`) и `docker-compose.yml` с профилями. Контекст сборки — папка `frontend/`; бэкенд в контейнеры не входит.

## 1. Зачем две вариации

| | `dev` | `prod` |
| --- | --- | --- |
| Задача | правки вживую, hot reload | отдача готового билда |
| Бандлер | `next dev` (Turbopack) | `next build` → `.next/standalone` |
| `node_modules` | из stage `deps`, скрыт анонимным volume | только трассированные Next зависимости |
| Исходники | bind mount `.:/app` | в раннер не попадают |
| Пользователь | root (пишет в volume) | `nextjs:nodejs`, uid 1001 |
| `NODE_ENV` | `development` | `production` |
| Размер, ориентировочно | 350–500 МБ | 180–250 МБ |

`dev` не копирует `.next`/`public`: всё даёт bind mount. `prod` не содержит devDependencies и исходников — только standalone-сервер Next.

## 2. Сборка и запуск (PowerShell)

Из папки `frontend`:

```powershell
cd C:\code\hackaton\hackaton\frontend

docker build --target prod -t rag-frontend:prod .
docker build --target dev -t rag-frontend:dev .
```

Compose — профили обязательны, иначе `docker compose up` не запустит ничего:

```powershell
docker compose --profile dev up --build      # http://localhost:3000
docker compose --profile prod up --build
docker compose --profile dev down -v
```

Прямой запуск без compose:

```powershell
docker run --rm -p 3000:3000 rag-frontend:prod
docker run --rm -p 3000:3000 -v "${PWD}:/app" -v /app/node_modules -v /app/.next rag-frontend:dev
```

После изменения `package.json` пересоздать анонимные volume с новыми зависимостями:

```powershell
docker compose --profile dev up --build --renew-anon-volumes
```

## 3. Устройство стадий

| Stage | База | Что делает |
| --- | --- | --- |
| `deps` | `node:22-alpine` | `npm ci` по `package-lock.json`; кэшируется по lock-файлу |
| `builder` | `node:22-alpine` | исходники + `node_modules` из `deps`, `npm run build` |
| `dev` | `node:22-alpine` | `node_modules` из `deps`, `EXPOSE 3000`, `npm run dev -- -H 0.0.0.0` |
| `prod` | `node:22-alpine` | `.next/standalone`, `.next/static`, `public`; non-root; `node server.js` |

- `output: "standalone"` в `next.config.ts` обязателен: `.next/standalone/server.js` не требует полного `node_modules`.
- Порт и адрес раннер берёт из `PORT` и `HOSTNAME`: `0.0.0.0:3000`.
- `public/` в репозитории нет, поэтому `builder` выполняет `mkdir -p public` — `COPY --from=builder /app/public` не падает ни при наличии, ни при отсутствии папки.
- `prod` объявлена последней, поэтому `docker build .` без `--target` собирает прод.
- `docker build --target dev` не собирает `builder` — BuildKit берёт только нужные стадии.

## 4. Размеры и слои

- `COPY package.json package-lock.json` отделено от `COPY . .`: правка кода не инвалидирует слой `npm ci`.
- Стадии `deps` и `builder` в итоговый образ не входят, но занимают место в кэше (суммарно ~400–600 МБ).
- В `prod` сначала копируется `standalone`, затем мелкие `static` и `public` — правка контента не пересобирает большой слой.
- Замер: `docker images rag-frontend` и `docker history rag-frontend:prod`.

## 5. Healthcheck

В `prod`-стадии:

```dockerfile
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:3000/ || exit 1
```

- `wget` есть в busybox внутри alpine, `curl` — нет, ставить не нужно.
- `start-period=15s` — запас на старт `server.js`.
- Проверка идёт на `127.0.0.1`, сервер слушает `0.0.0.0` — доступен.
- Статус: `docker inspect --format '{{.State.Health.Status}}' <container>`; `docker compose ps` показывает `healthy`. Compose-сервис `prod` наследует healthcheck из образа.

## 6. Windows: Docker Desktop + WSL2

- Нужны Linux-контейнеры и запущенный Docker Desktop (backend WSL2). Проверка: `docker --version` и `docker compose version`.
- Проект на `C:\` монтируется в контейнер через 9p — медленно и с ненадёжными событиями ФС. Быстрее и стабильнее держать репозиторий в файловой системе WSL (`~/code/...`) либо включить synchronized file shares в Docker Desktop.
- Hot reload: Next 16 по умолчанию использует Turbopack, который сам включает polling при работе в Docker. `WATCHPACK_POLLING=true` в compose оставлен как совместимость с webpack-режимом (`next dev --webpack`).
- Если Fast Refresh не видит правки: обновить Docker Desktop, проверить, что папка проекта не на сетевом диске; крайний вариант — запустить dev с `--webpack` при `WATCHPACK_POLLING=true`.

## 7. Как менять версию Node

- Единственная точка — `ARG NODE_VERSION=22` в начале `Dockerfile` (22 совпадает с CI; локально стоит Node 26).
- Сборка с другой версией: `docker build --target prod --build-arg NODE_VERSION=24 -t rag-frontend:prod .`
- В compose — через `build.args.NODE_VERSION`.
- После смены пересобрать `deps` без кэша (`--no-cache`) и прогнать `npm run build` в контейнере.

## 8. Ограничения

- Бэкенд не контейнеризуется и не запускается: демо работает на мок-слое `lib/api.ts`, реального API нет. При подключении API добавить сервис в compose и передать `NEXT_PUBLIC_API_URL`.
- Mock-режим: данные живут в памяти браузера (перезагрузка их теряет), PDF/DOCX не парсятся — только `.md` и `.txt`.
- `.env*` исключены из контекста сборки: переменные передавать через `environment` в compose или `--build-arg`.
- Нет nginx, TLS, сбора логов и томов для данных; образ собирается локально и в registry не публикуется.
- Multi-arch не настроен: на ARM (Apple Silicon) нужен `docker buildx build --platform linux/arm64`.

## 9. Чек-лист

- [ ] `docker --version` и `docker compose version` отвечают.
- [ ] `docker build --target prod -t rag-frontend:prod .` — успешно.
- [ ] `docker build --target dev -t rag-frontend:dev .` — успешно.
- [ ] `docker compose --profile dev up --build` → http://localhost:3000; правка `app/page.tsx` подхватывается без перезапуска.
- [ ] `docker compose --profile prod up --build` → страница открывается, `docker compose ps` показывает `healthy`.
- [ ] `docker run --rm -p 3000:3000 rag-frontend:prod` → 200, процесс работает от `nextjs`.
- [ ] `docker compose --profile dev down -v` и `docker compose --profile prod down`.
- [ ] `npm run check` в `frontend` не сломан: compose проходит `format:check`, `notes` в `.prettierignore`, `Dockerfile` Prettier не проверяет.
- [ ] `git status` — только `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `next.config.ts`, `notes/11-docker.md`.
