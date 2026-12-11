# 14. API-клиент: Hey API и подготовка интеграции

Фронтенд по-прежнему работает на мок-движке, но точка входа для реального API уже подготовлена: генератор клиента, контракт-скелет, рантайм-конфиг и типизированный адаптер. Когда бэкенд поднимут на другом устройстве, останется заменить спецификацию и подключить адаптер к фасаду `lib/api.ts`.

## 1. Выбор инструмента

| Требование | Решение |
|---|---|
| Клиент из OpenAPI без ручного кода | [`@hey-api/openapi-ts`](https://heyapi.dev) **0.99.0**, закреплён точной версией |
| Fetch без лишних зависимостей | плагин `@hey-api/client-fetch` встроен в генератор, рантайм-пакет не нужен |
| Строгая типизация | из спецификации генерятся `types.gen.ts` и типизированный SDK; маппинг — в наших типах |
| Next.js | рантайм-конфиг через `createClientConfig`, базовый URL из `NEXT_PUBLIC_API_URL` |
| Быстрая проверка без бэкенда | `api:check` (dry-run) и `api:smoke` на публичной petstore-спецификации |

npm-пакет требует Node.js **≥ 22.18**, TypeScript **≥ 5.5**. В проекте Node 26 локально, CI/Docker — Node 22 (свежая минорная версия).

## 2. Файлы

| Файл | Роль |
|---|---|
| `openapi/openapi.json` | контракт-скелет: документы, поиск, `/ask`, статусы, ошибки |
| `openapi/README.md` | как заменить на реальную спецификацию |
| `openapi-ts.config.ts` | конфиг генератора: вход из `OPENAPI_INPUT`, выход `lib/sdk/generated`, плагины |
| `lib/sdk/generated/` | сгенерированные `types.gen.ts`, `sdk.gen.ts`, `client.gen.ts`, `client/`, `core/` — **не редактировать** |
| `lib/sdk/runtime.ts` | `createClientConfig`: базовый URL, `credentials: "include"` |
| `lib/sdk/mapping.ts` | DTO бэкенда → доменные `Doc`, `Cite`, `Answer`, `SearchResult` |
| `lib/backend.ts` | типизированный адаптер: `alive`, `docs`, `doc`, `ask`, `search`, `upload`, `process`, `remove` |
| `scripts/api-postprocess.mjs` | добавляет `// @ts-nocheck` в сгенерированные файлы (см. §5) |

`lib/sdk/generated` и `.verify` исключены из ESLint и Prettier: это чужой сгенерированный код, его не форматируют и не правят руками.

## 3. Команды

```powershell
npm run api:generate   # сгенерировать клиент из openapi/openapi.json
npm run api:check      # dry-run: проверить, что спецификация и конфиг валидны
npm run api:smoke      # генерация из публичной petstore-спецификации в .verify/api-smoke
```

Реальная спецификация:

```powershell
$env:OPENAPI_INPUT = "http://192.168.1.50:8000/openapi.json"
npm run api:generate
```

## 4. Конфиг генератора

```ts
export default defineConfig({
  input: process.env["OPENAPI_INPUT"] ?? "./openapi/openapi.json",
  output: { path: "./lib/sdk/generated", clean: true },
  plugins: [
    { name: "@hey-api/client-fetch", runtimeConfigPath: "./lib/sdk/runtime" },
    "@hey-api/sdk",
    "@hey-api/typescript",
  ],
});
```

- `clean: true` — старые файлы удаляются, чтобы переименованные схемы не оставляли мусор.
- `runtimeConfigPath` — сгенерированный `client.gen.ts` импортирует `createClientConfig` из `lib/sdk/runtime.ts`, поэтому base URL и credentials задаются в одном месте, а не в сгенерированном коде.
- `@hey-api/sdk` даёт функции по `operationId` (`askKnowledge`, `listDocuments`, …), `@hey-api/typescript` — типы запросов/ответов.

## 5. Почему `@ts-nocheck` в сгенерированных файлах

Проект включает `exactOptionalPropertyTypes: true`. Сгенерированный fetch-клиент рассчитан на более мягкий режим и падает на `path?: Record<string, unknown>` / `body?: BodyInit` — это не ошибки нашего кода, а несовместимость флагов с шаблоном генератора. Вместо ослабления строгих флагов проекта сгенерированные файлы помечаются `// @ts-nocheck` скриптом после генерации. Типы из них всё равно используются адаптером, поэтому ошибки маппинга ловит typecheck.

## 6. Рантайм

```ts
export const createClientConfig: CreateClientConfig = (config) => ({
  ...config,
  baseUrl: API_URL,
  credentials: "include",
});
```

- `NEXT_PUBLIC_API_URL` — база бэкенда (по умолчанию `http://localhost:8000`), пробрасывается в браузер на этапе сборки.
- `NEXT_PUBLIC_API_MODE` — `mock` (по умолчанию) или `backend`; переключатель добавится в `lib/api.ts` на этапе подключения.
- CORS: бэкенд должен разрешать origin фронтенда (`CORS_ORIGINS=http://localhost:3000`) — иначе preflight упадёт до кода приложения.

## 7. Маппинг бэкенд → домен

| Домен | Поле API | Правило |
|---|---|---|
| `Doc.id` | `id`, `enterprise_id` | `be:{enterprise}:{id}` |
| `Doc.name` | `title` | как есть |
| `Doc.kind` | `source_filename` | расширение → `pdf/docx/md/txt`, неизвестное → `txt` |
| `Doc.status` | `status` | `uploaded→queued`, `processing→processing`, `processed→ready`, `failed→failed` |
| `Doc.pages` | `chunk_count` | пока нет чанков, `max(1, chunk_count)` |
| `Doc.progress`, `stage` | — | вычисляются из статуса на фронте |
| `Doc.error` | `error_message` | как есть |
| `Cite.docId` | `document_id` | `be:{enterprise}:{document_id}` |
| `Cite.chunkId` | `chunk_index` | `be:{document_id}:{chunk_index}` |
| `Cite.score` | `score` | нормализация `score / max(sources.score)` |
| `Cite.page` | `page` | `?? 1` |
| `Cite.snippet` | `excerpt` / `content` | как есть |
| `Answer.abstained` | `insufficient` | прямое отображение |
| `Answer.maxScore` | `sources[].score` | максимум сырого BM25 |

Адаптер возвращает доменные типы из `lib/types.ts`, поэтому компоненты не знают про поля и snake_case бэкенда.

## 8. Разрывы, которые закрывает бэкенд

- **Групповой режим:** `enterprise_id=group` сервер пока не поддерживает. Адаптер принимает enterprise slug как есть; для группы нужен серверный агрегат или веер запросов (решение — за бэкендом).
- **Стриминг:** `/ask` возвращает готовый JSON. `lib/api.ts` и `lib/stages.ts` ждут `phase → cites → token → done`; пока показываем фазы и печатаем ответ после ответа сервера.
- **Список предприятий:** эндпоинта нет — `ScopePicker` остаётся на конфиге `lib/config.ts`.
- **Фрагменты документа:** `GET /documents/{id}/chunks` отсутствует, `Doc.chunks` остаётся пустым; страница документа показывает метаданные и цитаты.
- **Нормализация скора:** делаем на фронте от максимума ответа, пока бэкенд не отдаст `score_max` или 0..1.
- **Тип/размер/страницы:** в схеме документа нет; тип выводим из `source_filename`, размер — 0.

## 9. Проверка

- `npm run api:check` — спецификация и конфиг валидны.
- `npm run api:smoke` — генерация из внешней petstore-спецификации в `.verify/api-smoke`: подтверждает, что инструмент не привязан к нашему файлу.
- `npm run api:generate` на контракт-скелете: 4 публичных файла + `client/` и `core/`, SDK с ожидаемыми `operationId`.
- `npm run typecheck` — адаптер и мапперы компилируются со всеми строгими флагами.
- `npm run lint` и `npm run format:check` — сгенерированные файлы исключены, наш код проходит.
- `npm run build` — production-сборка не тянет адаптер в бандл, пока он не подключён к фасаду.

## 10. Следующий шаг: подключение

1. Дождаться реального `openapi.json`, выполнить `npm run api:generate`, посмотреть диф и поправить `lib/sdk/mapping.ts`.
2. В `lib/api.ts` выбрать реализацию по `API_MODE`: `query` → `backend.ask`, `read`/`index` → `backend.upload` + polling, `failed` — ошибки адаптера.
3. Для загрузки: `upload` → `process` → polling `docs()` каждые 2 с до `ready`/`failed`; очередью и статусами уже управляет `lib/ingest.ts`.
4. Для чата: использовать `backend.ask` и массив фаз из `lib/stages.ts` до появления SSE; при `insufficient` — существующий экран отказа.
5. Проверить CORS на реальном хосте, обновить [12-backend-integration.md](12-backend-integration.md) фактическими полями.

## 11. Риски

- Сгенерированный код меняется при обновлении генератора — версия закреплена; обновлять осознанно и отдельным коммитом.
- Реальная спецификация может отличаться от скелета: имена `operationId`, nullable-поля и коды ошибок проверяются по дифу.
- `@hey-api/openapi-ts` требует Node ≥ 22.18: в CI и Docker должен быть свежий Node 22.
- Сгенерированные файлы коммитятся, чтобы сборка не зависела от запуска генератора; расхождение с `openapi/openapi.json` ловится повторной генерацией.
