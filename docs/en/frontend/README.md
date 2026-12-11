English | [Русский](../../ru/frontend/README.md)

# Frontend — RAG Studio (prototype)

The web interface for chatting over the documents of enterprises and the group
of companies. This is a **frontend prototype on a mock engine**: the whole data
layer is isolated in `frontend/lib/api.ts`; there are no network requests to
the backend. The backend is already implemented, but the connection has not
been made yet — see [integration.md](integration.md).

- Stack: Next.js 16 (App Router, Turbopack), React 19, TypeScript 5.9,
  TailwindCSS v4, HeroUI 3.2.9, lucide-react.
- State: React Context + `useReducer` + persist in `localStorage`.
- Demo corpus: 9 documents, enterprises `group`, `north`, `south`,
  `logistics`, `service`.

Chat screen — an answer with citations `[n]` and a sources panel:

![Chat — answer with citations and sources panel](../../assets/chat.png)

Knowledge base — documents, filters and the indexing queue:

![Knowledge base — documents, filters, indexing queue](../../assets/sources.png)

---

## 1. Screens

| Route | Screen | What it does |
| --- | --- | --- |
| `/` | Chat | a question in Russian, simulated streaming of the phases `search → rerank → generation`, Stop/Esc, Retry, copy, rating, sources panel, honest refusal |
| `/sources` | Knowledge base | drag&drop, indexing queue with progress, search/filters, reindexing, deletion with confirmation |
| `/sources/[id]` | Document | metadata, chunks with search, highlighting of the cited chunk via `?chunk=`, error retry |
| `/settings` | Settings | presets, top-K, threshold, rerank, chunk size/overlap, model, temperature, max tokens, system prompt, danger zone |

The `AppShell` frame: sidebar (navigation + history + theme), header with the
data-scope switcher (group / enterprise) and theme, mobile drawer.

---

## 2. Structure

```text
frontend/
├── app/                  # routes and global styles (App Router)
│   ├── page.tsx          # /
│   ├── sources/          # /sources, /sources/[id]
│   ├── settings/         # /settings
│   ├── providers.tsx
│   └── tokens.css        # the whole palette and animations
├── components/
│   ├── shell/            # AppShell, Sidebar, TopBar, ScopePicker, ThemeToggle
│   ├── chat/             # ChatView, MessageList, Answer, Citation, Composer, ...
│   ├── sources/          # SourcesView, UploadZone, SourceRow, IngestPanel, ...
│   ├── document/         # DocumentView, ChunkList, MetaGrid
│   └── settings/         # SettingsView, PresetPicker, ParamSlider, DangerZone
├── hooks/                # useMedia, useHydrated
├── lib/
│   ├── api.ts            # FACADE of the mock engine — the single replacement point for the backend
│   ├── types.ts          # domain types
│   ├── config.ts         # presets, enterprises, default settings, models
│   ├── store.tsx         # Context + reducer + persist
│   ├── reducer.ts        # pure state transitions
│   ├── ingest.ts         # upload/reindexing
│   ├── search.ts         # lexical search, threshold, rerank, near-miss
│   ├── answer.ts         # sentence selection and citation markers
│   ├── stages.ts         # stream simulation
│   ├── chunks.ts         # splitting into chunks
│   ├── corpus.ts         # demo corpus
│   ├── seed.ts           # seed_* documents
│   ├── scope.ts          # scope filtering
│   └── text.ts           # normalization, tokenizer, sentences
├── notes/                # analytics and plan (not runtime)
├── Dockerfile            # stages deps/builder/dev/prod
├── compose.yaml          # web + dev/prod profiles
├── next.config.ts        # output: "standalone"
└── package.json
```

---

## 3. State

`lib/store.tsx`:

- `State = { docs, threads, activeId, settings, scope, theme }`;
- reducer — pure transitions (`lib/reducer.ts`);
- persist in `localStorage` with a 240 ms debounce under the key `rag-studio:v1`;
- seed documents (`id` starting with `seed_`) are not saved but re-added on
  restore;
- the theme is stored separately under the key `rag-studio:theme` and applied
  before the first paint (`class` + `data-theme` on `<html>`,
  `light`/`dark`/`system`);
- chat history, settings, feedback and uploaded documents live **only** in the
  browser.

Enterprises and scope are defined in `lib/config.ts`: `group` (the group),
`north`, `south`, `logistics`, `service`. `group` is a client-side convention
of the mock engine; the backend has no such aggregate.

---

## 4. Mock engine: what is real, what is simulated

| Part | Status | Details |
| --- | --- | --- |
| Reading `.md`/`.txt` (also `.csv`/`.json` per the `ACCEPTED` list) | ✅ real | `file.text()`, an empty file is an error |
| Splitting into chunks | ✅ real | `lib/chunks.ts`, size/overlap from settings |
| Lexical search with an IDF-like weight | ✅ real | `lib/search.ts`: coverage + proximity, threshold, near-miss |
| Rerank | ✅ real (local) | when `settings.rerank`, sorting accounts for matches in the section title |
| Sentence selection and `[n]` markers | ✅ real | `lib/answer.ts`, up to 3 sentences from the top-3 chunks |
| Honest refusal | ✅ real | reasons `no_relevant_chunks` / `threshold_not_met` |
| Filtering by enterprise | ✅ real | `lib/scope.ts`, before the search |
| Indexing queue and progress | 🟡 simulated | `lib/ingest.ts`: delays and intermediate statuses |
| Token streaming | 🟡 simulated | `lib/stages.ts`: `phase → cites → token → done` with delays |
| PDF/DOCX | ⛔ no parsing | rejected with a "server-side parser needed" message |
| Real backend | ⛔ not connected | `fetch`/`EventSource` are absent in the frontend code |

The mock-stream event contract (`phase`, `cites`, `token`, `done`) mirrors the
designed SSE contract, but the backend currently returns the finished `/ask`
JSON.

Limitation: search is lexical, so synonyms and paraphrases are handled worse
than with embeddings.

---

## 5. Running

```powershell
cd frontend
Copy-Item .env.example .env    # compose variables only
npm ci
npm run dev                    # http://localhost:3000
```

Checks:

```powershell
npm run typecheck     # tsc --noEmit
npm run lint          # eslint .
npm run format:check  # prettier --check .
npm run check         # typecheck + lint + format:check
npm run build         # next build (output: standalone)
```

`frontend/.env.example` contains only `FRONTEND_IMAGE`, `FRONTEND_BIND`,
`FRONTEND_PORT` for Docker Compose. The variables `NEXT_PUBLIC_API_URL` /
`NEXT_PUBLIC_API_MODE` are mentioned in the notes but are **not used in the
code yet**.

---

## 6. Docker

`Dockerfile` — multi-stage:

| Stage | Purpose |
| --- | --- |
| `deps` | `npm ci` over `package-lock.json` |
| `builder` | `npm run build`, standalone build |
| `dev` | `next dev -H 0.0.0.0`, hot reload |
| `prod` | `.next/standalone`, non-root `nextjs`, `EXPOSE 3000`, healthcheck `wget /` |

`compose.yaml`:

```powershell
cd frontend
docker compose up --build                      # the web service (prod target)
docker compose --profile dev up --build        # hot reload
docker compose --profile prod up --build       # prod profile
```

> In `frontend/compose.yaml` the `web` service is declared without a profile,
> while `dev` and `prod` have profiles and the same port 3000. Running `web`
> and a profiled service together may conflict on the port; for local dev
> `npm run dev` is more reliable. This needs checking when the compose is
> reworked.

---

## 7. Code quality

- **TypeScript strict** + `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`,
  `noImplicitOverride`, `noImplicitReturns`, `noFallthroughCasesInSwitch`,
  `noUnusedLocals`, `noUnusedParameters`, `noPropertyAccessFromIndexSignature`,
  `verbatimModuleSyntax`, `moduleDetection: "force"`, `allowJs: false`.
- **ESLint 10** (flat config): Next core-web-vitals + typescript-eslint + React
  Compiler rules; `no-explicit-any`, `consistent-type-imports`, `no-console`
  (warn/error are allowed), `eqeqeq`, `prefer-const`.
- **Prettier 3** with `prettier-plugin-tailwindcss`; formats `app`,
  `components`, `hooks`, `lib`, configs.
- **CI** (`.github/workflows/frontend.yml`): Node 22, `npm ci`, `typecheck`,
  `lint`, `format:check`, `build` on push/PR with changes in `frontend/**`.
- No frontend unit tests (no test script/framework).

A detailed review of the quality policy — in
[`frontend/notes/09-quality.md`](../../../frontend/notes/09-quality.md).

---

## 8. Limitations

1. The backend is not connected: all data is the demo corpus and
   `localStorage`.
2. No authentication or permission control.
3. No real PDF/DOCX parsing and server-side indexing.
4. No SSE streaming from the server (only simulation).
5. No group mode on the backend (the group exists only in the mock).
6. No tests and e2e.
7. `NEXT_PUBLIC_API_URL` is not used yet.

---

## 9. Needs clarification

- The README mentions `.md/.txt`, but `ACCEPTED` in `lib/api.ts` also includes
  `.csv`, `.json`, `.markdown`; the error message mentions only `.md` and
  `.txt`.
- The notes assign the frontend to 4 enterprises + a group; in fact `config.ts`
  has five entries: `group`, `north`, `south`, `logistics`, `service`.
- `frontend/notes/12-backend-integration.md` describes an older backend
  state; the current code was verified against `main` at the last doc update.
- The behavior of the compose profiles `web`/`dev`/`prod` on one port needs
  checking.

---

## Related documents

- [integration.md](integration.md)
- [../architecture.md](../architecture.md)
- [../backend/api-contract.md](../backend/api-contract.md)
- [`frontend/notes/12-backend-integration.md`](../../../frontend/notes/12-backend-integration.md)
