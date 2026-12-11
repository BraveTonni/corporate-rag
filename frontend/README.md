# RAG Studio — фронтенд прототипа RAG-системы

Веб-интерфейс чата «вопрос — ответ» по документам **отдельных предприятий и группы компаний**: поиск по базе знаний, стриминг ответа, кликабельные цитаты на фрагменты, состояния обработки запроса и индексации, настройки поиска и генерации.

Это **рабочий интерфейс корпоративной RAG-системы**: документы, поиск, ответы и
цитаты приходят из FastAPI. Слой данных изолирован в [`lib/backend.ts`](lib/backend.ts)
и [`lib/api.ts`](lib/api.ts), компоненты не ходят в сеть сами. Мок-движок остаётся
аварийным режимом, если API недоступен.

## Быстрый старт

Локально нужны **Node.js 22** и npm — те же версии использует CI и Docker-образ.
Docker нужен только для запуска в контейнере.

### В общем стеке (Docker)

Из корня репозитория (frontend доступен на <http://localhost:3000>):

```powershell
.\scripts\up.ps1        # Windows PowerShell
```

```sh
sh scripts/up.sh        # Linux, macOS, WSL, Git Bash
```

Скрипт создаёт `frontend/.env` из шаблона и поднимает стек целиком, включая
production-сборку frontend.

### Только frontend в Docker

Из каталога `frontend/`:

```powershell
Copy-Item .env.example .env
docker compose up --build                  # production-образ, http://localhost:3000
```

Hot reload в контейнере настраивается профилем `dev`, но сервисы `dev`/`prod`
делят порт 3000 с сервисом `web`, поэтому надёжнее локальный `npm run dev` (см.
[Docker](#docker)).

### Локально

```powershell
cd frontend
npm ci
npm run dev        # http://localhost:3000
npm run build      # production-сборка
```

## Качество кода

Строгая проверка: `tsc` с `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes` и другими жёсткими флагами, ESLint 10 (Next core-web-vitals + typescript-eslint + правила React Compiler), Prettier 3 с сортировкой Tailwind-классов. Один вход для всего:

```powershell
npm run check         # typecheck + lint + format:check
npm run lint:fix      # автоисправления ESLint
npm run format        # Prettier
```

Отдельно: `npm run typecheck`, `npm run lint`, `npm run format:check`, `npm run build`.

CI (`.github/workflows/frontend.yml`) прогоняет typecheck, lint, format:check и build на каждый push/PR. Детали политики, найденные проблемы и конвенции — в [`notes/09-quality.md`](notes/09-quality.md).

## Стек

| Технология                      | Версия | Роль                                                                                                  |
| ------------------------------- | ------ | ----------------------------------------------------------------------------------------------------- |
| Next.js (App Router, Turbopack) | 16.5.1 | каркас, маршрутизация, SSR                                                                            |
| React                           | 19.3.1 | UI                                                                                                    |
| TypeScript                      | 5.9    | строгая типизация                                                                                     |
| TailwindCSS                     | 4.3.5  | утилиты и токены дизайна (CSS-конфиг, без `tailwind.config`)                                          |
| HeroUI (бывший NextUI)          | 3.2.9  | Button, Select, Drawer, Modal, AlertDialog, Slider, Switch, ProgressBar, Toast, Tooltip, ScrollShadow |
| lucide-react                    | 1.90.0 | иконки                                                                                                |
| react-markdown + remark-gfm     | 10 / 4 | рендер ответов                                                                                        |

## Docker

Две вариации в одном мультистейдж-`Dockerfile` (последняя стадия — production) и
`compose.yaml` с профилями:

```powershell
docker build --target prod -t rag-frontend:prod .
docker build --target dev -t rag-frontend:dev .
docker run --rm -p 3000:3000 rag-frontend:prod
```

`prod`: `node:22-alpine`, standalone-сборка, non-root пользователь, healthcheck. `dev`: bind mount и polling для hot reload на Windows. Подробности и чек-лист — [`notes/11-docker.md`](notes/11-docker.md).

Известное ограничение: сервис `web` (production) не имеет профиля и всегда
публикует порт 3000, а `dev`/`prod` используют тот же порт, поэтому команды с
`--profile dev`/`--profile prod` конфликтуют с `web` и требуют проверки при
доработке compose (см. [docs/ru/infrastructure/compose.md](../docs/ru/infrastructure/compose.md#7-caveats)).
Для разработки используйте `npm run dev`; весь стек из корня репозитория
поднимается через `scripts/up.*` (сервис `web`).

Docker на машине не установлен, поэтому образы не собирались; `next build` с `output: "standalone"` проверен локально.

## Экраны

| Маршрут         | Экран       | Что умеет                                                                                                                                                       |
| --------------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/`             | Чат         | вопрос на русском, стрим фаз `поиск → переранжирование → генерация`, Stop/Esc, Retry, копирование, оценка ответа, панель источников, честный отказ «нет ответа» |
| `/sources`      | База знаний | загрузка drag&drop, очередь индексации с прогрессом, поиск и фильтры, переиндексация, удаление с подтверждением                                                 |
| `/sources/[id]` | Документ    | метаданные, фрагменты с поиском, подсветка цитируемого чанка по `?chunk=`, повтор ошибки                                                                        |
| `/settings`     | Настройки   | пресеты, top-K, порог, rerank, chunk size/overlap, модель, temperature, max tokens, системный промпт, опасная зона                                              |

Область данных переключается в шапке: **Группа компаний** (поиск по всем предприятиям) или конкретное предприятие (только его документы). Предприятие указывается у каждого документа и в каждой цитате.

## Демо-сценарий (3 минуты)

1. `/` → «Как подключить датчик уровня топлива?» → фазы поиска/генерации, ответ с чипами `[1] [2]`, панель источников.
2. Клик по чипу → документ открылся на подсвеченном фрагменте (фрагменты из `GET …/chunks`).
3. Переключить область на «Предприятие A» → вопрос про метку BLE → ответ только по документам предприятия.
4. Спросить «Какая погода завтра в Париже?» → честный отказ.
5. `/sources` → загрузить `.md` → очередь и прогресс до «Готов», документ сразу находится поиском.
6. `/settings` → пресет «Точный» → на backend уходит Top-K 3.

## Как устроено

```
app/            маршруты, globals.css, провайдеры, тема без мигания
components/
  brand/        Mark — знак продукта
  shell/        AppShell, Sidebar, TopBar, ScopePicker, ThemeToggle, NavItem
  chat/         ChatView, MessageList, Message, Answer, Citation, Index, Composer, StatusLine, SourcesPanel
  sources/      SourcesView, UploadZone, SourceRow, IngestPanel, StatusBadge, DeleteDialog
  document/     DocumentView, ChunkList, MetaGrid
  settings/     SettingsView, PresetPicker, ParamSlider, Section, DangerZone
hooks/          useMedia
lib/
  types.ts      доменные типы (Doc, Chunk, Cite, Message, Thread, Settings, SeedEntry)
  config.ts     пресеты, предприятия, дефолтные настройки, модели
  api.ts        ФАСАД: чтение файла, нарезка, поиск+ответ, стрим — единственная точка замены на бэкенд
  store.tsx     React Context + useReducer + persist в localStorage
  reducer.ts    чистые переходы состояния
  ingest.ts     загрузка и переиндексация документов
  text.ts       нормализация, стеммер, токенайзер, предложения
  search.ts     BM25-подобный поиск, порог, rerank, near-miss
  answer.ts     выбор предложений и вставка маркеров цитат
  stages.ts     асинхронный генератор событий стрима (фазы/токены/мета)
  chunks.ts     нарезка на фрагменты, документ из SeedEntry
  corpus.ts     демо-корпус: 9 документов по 3 предприятиям + группа
  seed.ts       сборка документов корпуса, seed_* идентификаторы
  scope.ts      фильтрация по области, названия предприятий
  suggest.ts    подсказки вопросов под выбранную область
```

Правила кода: без комментариев, функции 5–25 строк, имена в одно-два слова, один компонент — один файл, данные появляются только через `lib/`, компоненты не ходят в сеть сами.

## Тема

Вся палитра, слои, акценты, типографика и движение — в одном файле [`app/tokens.css`](app/tokens.css): две темы (тёмная по умолчанию, светлая), четыре слоя поверхностей, графитовый ramp и патина нефрита как единственный акцент, статусные цвета, IBM Plex Sans + JetBrains Mono, утилиты `press`, `animate-rise`, `animate-fade` и слайд панели источников. Компоненты используют только токены — ни одного `#hex`, `oklch()` или `bg-white` в `.tsx`. Подробный разбор палитры и правил — [`notes/07-theming.md`](notes/07-theming.md), визуальный разбор и анимации — [`notes/13-visual.md`](notes/13-visual.md).

Переключение: кнопка в шапке, цикл `light → dark → system`, выбор хранится в `localStorage`, тема применяется до первой отрисовки без мигания.

## Бренд и иконки

Логотип — плоский знак-скобка с фрагментом (`components/brand/Mark.tsx`), он же повторяет нумерацию цитат в ответах. Исходник знака — [`public/brand/mark.svg`](public/brand/mark.svg), favicon — [`app/icon.svg`](app/icon.svg) и `app/favicon.ico`, иконка для iOS — `app/apple-icon.png`, иконки установки — `public/icons/`, манифест — [`public/manifest.json`](public/manifest.json), социальное превью — `app/opengraph-image.png`. Метаданные, ссылка на манифест и `themeColor` для тёмной и светлой темы — в [`app/layout.tsx`](app/layout.tsx).

## Мок-движок: что честно, а что имитация

- **Реально:** нарезка `.md/.txt` на фрагменты, лексический поиск с IDF, порог релевантности, переранжирование, выбор предложений, вставка цитат, честный отказ при нулевой релевантности, фильтрация по предприятию.
- **Имитация:** очередь индексации с задержками, стриминг токенов, латентность. Контракт событий (`phase → cites → token → done`) совпадает с будущим SSE.
- **Ограничение:** поиск лексический, поэтому синонимы и перефразирования понимает хуже, чем эмбеддинги. PDF и DOCX принимаются, но в демо-режиме дают понятную ошибку «нужен серверный парсер».

## Подключение бэкенда

API-клиент генерируется из OpenAPI через **Hey API** (`@hey-api/openapi-ts`). Спецификация-скелет лежит в [`openapi/openapi.json`](openapi/openapi.json), конфиг — [`openapi-ts.config.ts`](openapi-ts.config.ts), результат — `lib/sdk/generated` (не редактируется вручную).

```powershell
npm run api:generate   # из openapi/openapi.json
npm run api:check      # dry-run проверки спецификации
npm run api:smoke      # проверка генератора на внешней petstore-спецификации
$env:OPENAPI_INPUT = "http://<backend>:8000/openapi.json"; npm run api:generate
```

Рантайм-конфиг (`lib/sdk/runtime.ts`) берёт `NEXT_PUBLIC_API_URL`, адаптер
[`lib/backend.ts`](lib/backend.ts) типизирует ответы и маппит их в доменные типы
`lib/types.ts`. `NEXT_PUBLIC_API_MODE`: `auto` (по умолчанию — подключиться к API
и откатиться на мок при недоступности), `backend` или `mock`.

Интеграция использует: список предприятий, документы (групповой и по
предприятию), загрузку/обработку/переиндексацию/удаление, чанки документа,
поиск, `/ask` и SSE `/ask/stream` с фазами и токенами. Если LLM недоступна,
интерфейс показывает извлечённый из найденных фрагментов ответ с теми же
цитатами. История и настройки остаются в `localStorage`.

1. Реализовать/получить реальную спецификацию, выполнить `npm run api:generate`, поправить `lib/sdk/mapping.ts`.
2. В `lib/api.ts` выбрать реализацию по `NEXT_PUBLIC_API_MODE`: `backend.ask`, загрузка + polling, ошибки адаптера; сигнатуры фасада сохранить.
3. Настроить CORS на бэкенде (`CORS_ORIGINS` должен включать `http://localhost:3000`).
4. Для чата использовать `lib/stages.ts` до появления SSE; при `insufficient` — существующий отказ.

Бэкенд уже реализован (FastAPI, MinerU, BM25, DeepSeek) и запускается вместе с frontend корневым [`compose.yaml`](../compose.yaml) на <http://localhost:8000>. Фактический API, маппинг полей и разрывы, которые нужно закрыть вдвоём (групповой режим, SSE-стриминг, справочник предприятий, chunks-endpoint), — в [`notes/12-backend-integration.md`](notes/12-backend-integration.md).

## Анализ и план

Вся аналитика — в [`notes/`](notes/): базовый функционал RAG, разбор 12 продуктов, UX-паттерны и информационная архитектура, стек и грабли HeroUI v3, справочник API компонентов, итоговый план [`notes/PLAN.md`](notes/PLAN.md) и контракт бэкенда.

Статус по ТЗ — в [`notes/08-compliance.md`](notes/08-compliance.md): фронтенд-периметр, что закрыто, что ждёт бэкенд и что можно доделать до него. Строгие проверки кода — [`notes/09-quality.md`](notes/09-quality.md), порядок merge с backend — [`notes/10-merge.md`](notes/10-merge.md), контейнеры — [`notes/11-docker.md`](notes/11-docker.md).
