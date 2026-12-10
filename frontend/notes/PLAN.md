# PLAN. Реализация RAG-фронтенда

**Продукт:** «RAG Studio» — рабочее пространство, где ответы строятся только по загруженным документам, с проверяемыми цитатами.
**Стек:** Next.js 16 (App Router, TS) · TailwindCSS v4 · HeroUI v3 · lucide-react · react-markdown.
**Режим:** фронтенд-демо на мок-движке; контракт API изолирован в `lib/api.ts`.

---

## 0. Требования ТЗ и где они закрыты

| Требование | Решение | Где |
|---|---|---|
| Веб-интерфейс для работы с RAG | 4 экрана: чат, база знаний, документ, настройки | `app/*` |
| Ввод запросов на естественном языке (рус.) | `ChatComposer` с авто-ростом, Enter/Shift+Enter, примеры вопросов, русские плейсхолдеры | `components/chat/Composer.tsx` |
| Удобное отображение ответов | markdown-рендер, абзацы, списки, таблицы, инлайн-цитаты, панель источников, метрики ответа | `components/chat/Answer.tsx` |
| Отображение состояния обработки | фазы `retrieving → reranking → generating`, стрим токенов, Stop/Retry, статусы индексации с прогрессом | `lib/stages.ts`, `components/chat/StatusLine.tsx` |
| Работа с предприятиями и группой компаний | измерение `enterpriseId` у документов, переключатель области «Группа / предприятие» в шапке, фильтрация поиска и базы знаний по области, имя предприятия на каждом источнике | `lib/config.ts`, `lib/scope.ts`, `components/shell/ScopePicker.tsx` |

**Область поиска (scope):** `group` — вся группа компаний (поиск по документам всех предприятий); `<enterpriseId>` — только документы выбранного предприятия. Корпоративные документы принадлежат предприятию `group` и видны только в области «Группа». Ответы, источники и счётчики всегда подписаны предприятием, чтобы пользователь понимал, чьи данные в ответе.

---

## 1. Объём: что реализуем

Взято из must-списка (01 §5.1) и P0 (03 §11):

| # | Возможность | Реализация |
|---|---|---|
| F1 | Загрузка источников | drag&drop + выбор файлов, `.md/.txt` реально парсятся, остальные — честная ошибка формата |
| F2 | Коллекции | одна коллекция «База знаний» + фильтры, без мультиворкспейса |
| F3 | Статус индексации | `queued → processing → ready/failed`, прогресс, очередь, переиндексация |
| F4 | Просмотр источника | страница документа: метаданные, чанки, подсветка цитируемого |
| F5 | Поиск-плейграунд | **нет** (перенесено в P1) |
| F6 | Чат со стримом | фазы retrieve/rerank/generate, Stop, Retry, копирование, «Детали» |
| F7 | Цитаты до фрагмента | inline-чипы `[n]`, popover-превью, панель источников, deep link `?chunk=` |
| F8 | Отказ «не знаю» | порог скора, текст отказа, near-miss, CTA «Загрузить документ» |
| F9 | Обратная связь | 👍/👎 на ответе (локально, со сменой иконки) |
| F10 | Переиндексация | кнопка в документе и в списке, повторный прогон статусов |
| F11 | Удаление | подтверждение, удаление из корпуса, тост |
| F12 | Настройки | пресеты + retrieval/generation/prompt, autosave |
| F13 | История | список тредов в sidebar, новый чат, удаление треда |
| F14–F17 | Эксперименты, RAGAS, аналитика, доступ | **нет**, только задел в структуре |

**Не делаем:** auth, реальный бэкенд, парсинг PDF/DOCX, загрузку файлов на сервер, мультиколлекции, сравнение моделей.

---

## 2. Экраны и маршруты

```
/                     → Chat (основной экран)
/sources              → База знаний: очередь, таблица, загрузка
/sources/[id]         → Документ: метаданные, чанки, подсветка ?chunk=
/settings             → Настройки поиска и генерации
```

Каркас `AppShell`: sidebar (навигация + история + тема) → контент; на `<md` sidebar уходит в Drawer, открывается из TopBar.

### Chat
- `TopBar`: название треда, «Новый чат», переключатель панели источников.
- `MessageList`: пустое состояние с 4 примерами вопросов; сообщения; `StreamingStatus`; ошибки; автоскролл у нижней кромки.
- `Composer`: авто-рост `TextArea`, Enter — отправить, Shift+Enter — перенос, `/` — фокус, Esc — стоп, счётчик символов, Stop на месте Send.
- `SourcesPanel`: источники текущего ответа, score, сниппет, клик → документ.

### Sources
- `UploadZone` (drag&drop + кнопка), `IngestQueue` (активные загрузки/индексация), `SourceTable` (поиск, фильтр по статусу, сортировка по дате), строка → документ, действия: переиндексация, удаление.

### Document
- Шапка: имя, тип, размер, страницы, чанки, дата, статус, действия.
- `ChunkList`: поиск по тексту, подсветка активного чанка из `?chunk=`, токены/страница/секция.
- Если документ `processing` — прогресс; `failed` — причина + повтор.

### Settings
- Пресеты «Точный / Сбалансированный / Широкий» (K, порог, rerank).
- Секция «Поиск»: Top-K, порог, rerank.
- Секция «Нарезка»: chunk size, overlap + предупреждение «влияет на новые документы».
- Секция «Генерация»: модель, temperature, max tokens.
- Секция «Промпт»: textarea со счётчиком.
- Autosave (debounce 600 мс) + «Сохранено HH:MM»; «Сбросить к пресету».
- Danger zone: очистить историю, очистить базу.

---

## 3. Данные (мок-контракт)

```ts
type Status = "queued" | "processing" | "ready" | "failed" | "stale"

type Chunk = {
  id: string
  docId: string
  index: number
  page: number
  section: string
  text: string
  tokens: number
}

type Doc = {
  id: string
  name: string
  kind: "pdf" | "docx" | "md" | "txt"
  size: number
  pages: number
  status: Status
  progress: number
  stage: string
  chunks: Chunk[]
  addedAt: string
  error?: string
}

type Cite = {
  n: number
  chunkId: string
  docId: string
  title: string
  page: number
  snippet: string
  score: number
}

type Phase = "retrieving" | "reranking" | "generating"

type Message = {
  id: string
  role: "user" | "assistant"
  text: string
  cites: Cite[]
  status: "streaming" | "done" | "stopped" | "abstained" | "error"
  phase?: Phase
  createdAt: string
  feedback?: "up" | "down"
  meta?: { model: string; latency: number; tokens: number; reason?: string }
}

type Thread = { id: string; title: string; messages: Message[]; createdAt: string }

type Settings = {
  topK: number
  threshold: number
  rerank: boolean
  chunkSize: number
  overlap: number
  model: string
  temperature: number
  maxTokens: number
  prompt: string
}
```

Состояние: React Context + `useReducer`, персист в `localStorage` (`rag-studio:v1`): треды, пользовательские документы, настройки. Предзагруженный корпус пересобирается из `lib/seed.ts`.

### API-фасад (`lib/api.ts`)
| Функция | Возврат | Назначение |
|---|---|---|
| `query(question, settings)` | `{cites, text, abstained, maxScore}` | поиск + синтез ответа |
| `chunkFile(file, settings)` | `{text, docs}` | парсинг `.md/.txt` и нарезка |
| `streamEvents(plan)` | `AsyncIterable<Event>` | фазы + токены + done (задержки) |
| `upload(file, settings)` | `Doc` | черновик документа в статусе queued |

Контракт на будущее (SSE): `phase → sources → token → usage → done`, `finish_reason: stop|length|abstained`, `citations[]` с `doc_id/chunk_id/page/start/end/score`.

### Мок-движок
- `text.ts`: нормализация (lowercase, ё→е), стеммер-обрезка русских окончаний, токенайзер, разбиение на предложения.
- `search.ts`: BM25 по чанкам `ready`-документов и по запросу; фильтр по порогу; `rerank` — лёгкий буст по заголовку/секции (имитация cross-encoder); нормализация скора в 0..1.
- `answer.ts`: выбирает 2–3 информативных предложения из топ-чанков, вставляет маркеры `[n]`; при пустом результате — отказ с near-miss.
- `stages.ts`: тайминги фаз (retrieve 350–500 мс, rerank 250–350 мс, токены 12–25 мс).

---

## 4. Структура файлов

```
app/
  layout.tsx            серверный каркас, lang=ru, тема по умолчанию dark
  providers.tsx         "use client": StoreProvider + Toast.Provider
  globals.css           tailwind + heroui + токены + база
  page.tsx              Chat
  sources/page.tsx
  sources/[id]/page.tsx
  settings/page.tsx
  not-found.tsx
components/
  shell/  AppShell · Sidebar · NavItem · TopBar · ThemeToggle · MobileNav
  chat/   ChatView · MessageList · Message · Answer · Citation · CitationPopover
          SourcesPanel · SourceCard · StatusLine · Composer · EmptyChat · MessageActions
  sources/ SourcesView · SourceTable · UploadZone · UploadItem · StatusBadge · DeleteDialog
  document/ DocumentView · ChunkList · MetaGrid
  settings/ SettingsView · PresetPicker · ParamSlider · ParamSwitch · ParamText
  ui/     EmptyState · ErrorState · HelpTip · KeyHint · SectionCard · CopyButton · Markdown
hooks/    useChat · useUpload · useCompact
lib/      types · store · api · seed · text · search · answer · stages · format · theme
```

Правила кода: без комментариев; функции 5–25 строк; имена 1–2 слова; один компонент — один файл; данные фетчатся только в `lib/api.ts`; компоненты получают props/hook, не ходят в сеть сами.

---

## 5. Дизайн-система

- Тема HeroUI, акцент — индиго `oklch(0.62 0.195 253.83)` (дефолт), radius 0.5rem.
- Фон `bg-background`, поверхности `bg-surface`, вторичные `bg-surface-secondary`, границы `border-border`, приглушённый текст `text-muted`.
- Статусы: success/ready — `success`, processing — `warning` + спиннер, failed — `danger`, queued — `muted`, stale — `warning`.
- Типографика: системный sans с кириллицей, чат 15 px / 1.65, метаданные 12–13 px, моно для ID и чанков.
- Сетка: sidebar 264, чат 768, панель 340; отступы 4/8/12/16/24; радиусы 8/12/16.
- Тема: `dark` по умолчанию, переключатель light/dark/system в sidebar; `color-scheme` синхронно; без мигания (inline-скрипт).
- Иконки lucide: `MessageSquare`, `Library`, `Settings`, `Send`, `Square`, `Plus`, `Trash2`, `RefreshCw`, `Search`, `FileText`, `Check`, `CircleAlert`, `Sun`, `Moon`, `Upload`, `Quote`, `Copy`, `ThumbsUp/Down`, `ChevronRight`, `PanelRight`, `Menu`, `Sparkles`, `Clock`, `Braces`.

---

## 6. Этапы

| Этап | Содержание | Проверка |
|---|---|---|
| 1. Фундамент | токены/CSS, `types`, `text`, `search`, `answer`, `seed`, `api`, `stages` | `npm run build`; юнит-прогон поиска в node-скрипте |
| 2. Состояние | `store` (reducer + persist), провайдер, тосты, тема | смена настроек и тредов сохраняется после перезагрузки |
| 3. Каркас | `AppShell`, sidebar, topbar, мобильный drawer, тема | навигация между 4 экранами, mobile 390 px |
| 4. Чат | композер, лента, стрим фаз, цитаты, панель источников, отказ, Stop/Retry | демо-сценарий №2 и №3 из 01 §5.3 |
| 5. Источники | загрузка, очередь, статусы, таблица, удаление, переиндексация | загрузка `.md`, ошибка `.pdf`, прогресс до ready |
| 6. Документ | метаданные, чанки, подсветка из `?chunk=`, действия | переход из цитаты в чанк |
| 7. Настройки | пресеты, параметры, autosave, danger zone | изменение topK влияет на ответ; пресет заполняет поля |
| 8. Полировка | пустые состояния, скелетоны, a11y, reduced motion, `typecheck`, build | полный build без ошибок и предупреждений |

---

## 7. Приёмка (definition of done)

- [x] `npm run build` и `npm run typecheck` проходят.
- [x] Все 4 экрана открываются, навигация работает, на мобильном sidebar в drawer.
- [x] Вопрос по предзагруженным документам даёт стрим-ответ с чипами `[n]`, клик открывает документ с подсвеченным чанком.
- [x] Вопрос вне корпуса даёт честный отказ без выдуманных фактов + near-miss.
- [x] Stop обрывает стрим, частичный текст сохраняется; Retry повторяет запрос.
- [x] Загрузка `.md` доводит документ до `ready` и он начинает находиться поиском; `.pdf` даёт понятную ошибку формата.
- [x] Удаление спрашивает подтверждение; переиндексация показывает прогресс.
- [x] Настройки: пресеты, autosave, сброс; изменение top-K/порога реально меняет выдачу.
- [x] Тёмная/светлая тема переключается без мигания; статусы читаемы в обеих.
- [x] Нет комментариев в коде; большинство файлов < 150 строк (`lib/store.tsx` — контейнер состояния, `lib/corpus.ts` — данные).
- [x] `notes/` с анализом и планом закоммичены в ветку `feat/rag-frontend`.

---

## 8. Статус реализации

Реализовано полностью: 4 экрана, мок-движок (BM25 + порог + rerank + near-miss), стриминг фаз, цитаты с deep link, загрузка `md/txt`, переиндексация, удаление, настройки с пресетами, история тредов, область «группа/предприятие», две темы из единого `app/tokens.css`, пружинные анимации, мобильный drawer.

Проверено: `npm run build`, `npm run typecheck`, браузерные сценарии Playwright (ответ по Q3, честный отказ, переход по цитате в подсвеченный чанк, светлая/тёмная темы, мобильный вид и drawer) — ошибок консоли нет.

Отложено осознанно: реальный бэкенд (контракт в [06-backend-contract.md](06-backend-contract.md)), PDF/DOCX-парсинг, авторизация, мультиколлекции, retrieval-плейграунд, оценка качества.

Полная сверка с ТЗ по фронтенд-периметру — в [08-compliance.md](08-compliance.md). Строгие проверки кода — в [09-quality.md](09-quality.md), подготовка ветки к merge — в [10-merge.md](10-merge.md), контейнеры — в [11-docker.md](11-docker.md).
