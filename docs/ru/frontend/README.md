[English](../../en/frontend/README.md) | Русский

# Frontend — RAG Studio (прототип)

Веб-интерфейс чата по документам предприятий и группы компаний. Это
**frontend-прототип на мок-движке**: весь слой данных изолирован в
`frontend/lib/api.ts`, сетевых запросов к backend нет. Backend уже реализован,
но подключение ещё не сделано — см. [integration.md](integration.md).

- Стек: Next.js 16 (App Router, Turbopack), React 19, TypeScript 5.9,
  TailwindCSS v4, HeroUI 3.2.9, lucide-react.
- Состояние: React Context + `useReducer` + persist в `localStorage`.
- Демо-корпус: 9 документов, предприятия `group`, `north`, `south`,
  `logistics`, `service`.

Экран чата — ответ с цитатами `[n]` и панель источников:

![Чат — ответ с цитатами и панелью источников](../../assets/chat.png)

База знаний — документы, фильтры и очередь индексации:

![База знаний — документы, фильтры, очередь индексации](../../assets/sources.png)

---

## 1. Экраны

| Маршрут | Экран | Что делает |
| --- | --- | --- |
| `/` | Чат | вопрос на русском, имитация стрима фаз `поиск → rerank → генерация`, Stop/Esc, Retry, копирование, оценка, панель источников, честный отказ |
| `/sources` | База знаний | drag&drop, очередь индексации с прогрессом, поиск/фильтры, переиндексация, удаление с подтверждением |
| `/sources/[id]` | Документ | метаданные, фрагменты с поиском, подсветка цитируемого чанка по `?chunk=`, повтор ошибки |
| `/settings` | Настройки | пресеты, top-K, порог, rerank, chunk size/overlap, модель, temperature, max tokens, системный промпт, опасная зона |

Каркас `AppShell`: sidebar (навигация + история + тема), шапка с переключателем
области данных (группа / предприятие) и темой, мобильный drawer.

---

## 2. Структура

```text
frontend/
├── app/                  # маршруты и глобальные стили (App Router)
│   ├── page.tsx          # /
│   ├── sources/          # /sources, /sources/[id]
│   ├── settings/         # /settings
│   ├── providers.tsx
│   └── tokens.css        # вся палитра и анимации
├── components/
│   ├── shell/            # AppShell, Sidebar, TopBar, ScopePicker, ThemeToggle
│   ├── chat/             # ChatView, MessageList, Answer, Citation, Composer, ...
│   ├── sources/          # SourcesView, UploadZone, SourceRow, IngestPanel, ...
│   ├── document/         # DocumentView, ChunkList, MetaGrid
│   └── settings/         # SettingsView, PresetPicker, ParamSlider, DangerZone
├── hooks/                # useMedia, useHydrated
├── lib/
│   ├── api.ts            # ФАСАД мок-движка — единственная точка замены на backend
│   ├── types.ts          # доменные типы
│   ├── config.ts         # пресеты, предприятия, дефолтные настройки, модели
│   ├── store.tsx         # Context + reducer + persist
│   ├── reducer.ts        # чистые переходы состояния
│   ├── ingest.ts         # загрузка/переиндексация
│   ├── search.ts         # лексический поиск, порог, rerank, near-miss
│   ├── answer.ts         # выбор предложений и маркеры цитат
│   ├── stages.ts         # имитация стрима
│   ├── chunks.ts         # нарезка на фрагменты
│   ├── corpus.ts         # демо-корпус
│   ├── seed.ts           # seed_* документы
│   ├── scope.ts          # фильтрация по области
│   └── text.ts           # нормализация, токенайзер, предложения
├── notes/                # аналитика и план (не рантайм)
├── Dockerfile            # стадии deps/builder/dev/prod
├── compose.yaml          # web + профили dev/prod
├── next.config.ts        # output: "standalone"
└── package.json
```

---

## 3. Состояние

`lib/store.tsx`:

- `State = { docs, threads, activeId, settings, scope, theme }`;
- reducer — чистые переходы (`lib/reducer.ts`);
- persist в `localStorage` с debounce 240 мс по ключу `rag-studio:v1`;
- seed-документы (`id` начинается с `seed_`) не сохраняются, а добавляются при
  восстановлении;
- тема хранится отдельно по ключу `rag-studio:theme` и применяется до первой
  отрисовки (`class` + `data-theme` на `<html>`, `light`/`dark`/`system`);
- история чатов, настройки, фидбек и загруженные документы живут **только** в
  браузере.

Предприятия и область заданы в `lib/config.ts`:
`group` (группа), `north`, `south`, `logistics`, `service`. `group` — это
клиентская конвенция мок-движка; на backend такого агрегата нет.

---

## 4. Мок-движок: что реально, что имитация

| Часть | Статус | Детали |
| --- | --- | --- |
| Чтение `.md`/`.txt` (а также `.csv`/`.json` по списку `ACCEPTED`) | ✅ реально | `file.text()`, пустой файл — ошибка |
| Нарезка на чанки | ✅ реально | `lib/chunks.ts`, размер/перекрытие из настроек |
| Лексический поиск с IDF-подобным весом | ✅ реально | `lib/search.ts`: coverage + proximity, порог, near-miss |
| Rerank | ✅ реально (локально) | при `settings.rerank` сортировка учитывает совпадения в заголовке раздела |
| Выбор предложений и маркеры `[n]` | ✅ реально | `lib/answer.ts`, до 3 предложений из top-3 фрагментов |
| Честный отказ | ✅ реально | причины `no_relevant_chunks` / `threshold_not_met` |
| Фильтрация по предприятию | ✅ реально | `lib/scope.ts`, до поиска |
| Очередь индексации и прогресс | 🟡 имитация | `lib/ingest.ts`: задержки и промежуточные статусы |
| Стриминг токенов | 🟡 имитация | `lib/stages.ts`: `phase → cites → token → done` с задержками |
| PDF/DOCX | ⛔ нет парсинга | отклоняются с сообщением «нужен серверный парсер» |
| Реальный backend | ⛔ не подключён | `fetch`/`EventSource` в коде frontend отсутствуют |

Контракт событий мок-стрима (`phase`, `cites`, `token`, `done`) повторяет
проектный SSE-контракт, но backend сейчас отдаёт готовый JSON `/ask`.

Ограничение: поиск лексический, поэтому синонимы и перефразирования
обрабатываются хуже, чем эмбеддингами.

---

## 5. Запуск

```powershell
cd frontend
Copy-Item .env.example .env    # только compose-переменные
npm ci
npm run dev                    # http://localhost:3000
```

Проверки:

```powershell
npm run typecheck     # tsc --noEmit
npm run lint          # eslint .
npm run format:check  # prettier --check .
npm run check         # typecheck + lint + format:check
npm run build         # next build (output: standalone)
```

`frontend/.env.example` содержит только `FRONTEND_IMAGE`, `FRONTEND_BIND`,
`FRONTEND_PORT` для Docker Compose. Переменные `NEXT_PUBLIC_API_URL` /
`NEXT_PUBLIC_API_MODE` упоминаются в заметках, но **в коде пока не
используются**.

---

## 6. Docker

`Dockerfile` — multi-stage:

| Стадия | Назначение |
| --- | --- |
| `deps` | `npm ci` по `package-lock.json` |
| `builder` | `npm run build`, standalone-сборка |
| `dev` | `next dev -H 0.0.0.0`, hot reload |
| `prod` | `.next/standalone`, non-root `nextjs`, `EXPOSE 3000`, healthcheck `wget /` |

`compose.yaml`:

```powershell
cd frontend
docker compose up --build                      # сервис web (prod-таргет)
docker compose --profile dev up --build        # hot reload
docker compose --profile prod up --build       # prod-профиль
```

> В `frontend/compose.yaml` сервис `web` объявлен без профиля, а `dev` и `prod`
> — с профилями и тем же портом 3000. При совместном запуске `web` и
> профильного сервиса возможен конфликт порта; для локального dev надёжнее
> `npm run dev`. Это требует проверки при доработке compose.

---

## 7. Качество кода

- **TypeScript strict** + `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`,
  `noImplicitOverride`, `noImplicitReturns`, `noFallthroughCasesInSwitch`,
  `noUnusedLocals`, `noUnusedParameters`, `noPropertyAccessFromIndexSignature`,
  `verbatimModuleSyntax`, `moduleDetection: "force"`, `allowJs: false`.
- **ESLint 10** (flat config): Next core-web-vitals + typescript-eslint + правила
  React Compiler; `no-explicit-any`, `consistent-type-imports`, `no-console`
  (warn/error разрешены), `eqeqeq`, `prefer-const`.
- **Prettier 3** с `prettier-plugin-tailwindcss`; форматируются `app`,
  `components`, `hooks`, `lib`, конфиги.
- **CI** (`.github/workflows/frontend.yml`): Node 22, `npm ci`, `typecheck`,
  `lint`, `format:check`, `build` на push/PR с изменениями в `frontend/**`.
- Автотестов frontend нет (нет тестового скрипта/фреймворка).

Подробный разбор политики качества — в
[`frontend/notes/09-quality.md`](../../../frontend/notes/09-quality.md).

---

## 8. Ограничения

1. Backend не подключён: все данные — демо-корпус и `localStorage`.
2. Нет аутентификации и разграничения прав.
3. Нет реального парсинга PDF/DOCX и серверного индексирования.
4. Нет SSE-стриминга от сервера (только имитация).
5. Нет группового режима на backend (группа — только в моке).
6. Нет тестов и e2e.
7. `NEXT_PUBLIC_API_URL` ещё не задействован.

---

## 9. Требует уточнения

- README упоминает `.md/.txt`, но `ACCEPTED` в `lib/api.ts` включает также
  `.csv`, `.json`, `.markdown`; сообщение об ошибке говорит только про `.md` и
  `.txt`.
- Заметки относят фронтенд к 4 предприятиям + группе; фактически в `config.ts`
  пять записей: `group`, `north`, `south`, `logistics`, `service`.
- `frontend/notes/12-backend-integration.md` описывает более старое состояние
  backend; актуальный код сверялся с `main` на момент обновления документа.
- Поведение профилей compose `web`/`dev`/`prod` на одном порту требует проверки.

---

## Связанные документы

- [integration.md](integration.md)
- [../architecture.md](../architecture.md)
- [../backend/api-contract.md](../backend/api-contract.md)
- [`frontend/notes/12-backend-integration.md`](../../../frontend/notes/12-backend-integration.md)
