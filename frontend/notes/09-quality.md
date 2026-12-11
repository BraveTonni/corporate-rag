# 09. Качество кода: типы, линтер, форматтер

Анализ и внедрение строгого тулчейна во фронтенде. Цель — чтобы ошибки ловились до ревью: жёсткая типизация, единый формат, линт правил Next/React и автоматическая проверка в CI.

Дата проверки: 11.12.2026. Все версии сверены в npm registry.

---

## 1. Итог

| Проверка | До | После |
|---|---|---|
| `tsc --noEmit` со строгими флагами | 23 ошибки | **0** |
| `eslint .` | 4 ошибки, 1 предупреждение | **0** |
| `prettier --check .` | не проходил (файлы не отформатированы) | **проходит** |
| `next build` | проходит | проходит |

Новый гейт: `npm run check` = typecheck → lint → format:check. CI в `.github/workflows/frontend.yml` прогоняет его и сборку на каждый push/PR, затрагивающий `frontend/**`.

---

## 2. Выбор инструментов

| Задача | Выбор | Версия | Почему |
|---|---|---|---|
| Типы | TypeScript | 5.9 | уже в стеке; 7.x не берём: `eslint-config-next` требует API TS < 6.1 |
| Линт | ESLint | 10.16 | ESLint 9 в 2026 EOL; `eslint-config-next@16.5.1` официально поддерживает 9 и 10 |
| Правила Next/React | `eslint-config-next` | 16.5.1 | core-web-vitals + react-hooks (React Compiler правила) + typescript-eslint |
| Совместимость с форматтером | `eslint-config-prettier` | 10.2 | отключает стилевые правила ESLint в пользу Prettier |
| Форматер | Prettier | 3.10.2 | стандарт, поддерживает Tailwind v4 через плагин |
| Сортировка классов | `prettier-plugin-tailwindcss` | 0.8.1 | единый порядок Tailwind-утилит, `tailwindStylesheet` на `app/globals.css` |

Альтернативы отклонены: Biome (быстрее, но правила react-hooks/Next неполные), dprint (нет экосистемы Tailwind/Next), только tsc (не ловит ошибки хуков), ESLint 9 (EOL). Prettier и ESLint не конфликтуют благодаря `eslint-config-prettier/flat` последним в flat-конфиге.

## 3. Строгий TypeScript

Флаги в `tsconfig.json` (сверх `strict: true`):

| Флаг | Что ловит | Пример из проекта |
|---|---|---|
| `noUncheckedIndexedAccess` | индекс может вернуть `undefined` | `hits[0]` в `lib/answer.ts`, `next[0]` в слайдере |
| `exactOptionalPropertyTypes` | нельзя передать `undefined` в опциональное поле | патчи сообщения (`phase: undefined`), `className={cond ? x : undefined}` в HeroUI |
| `noImplicitOverride` | забытый `override` | задел под компоненты классов |
| `noImplicitReturns` | ветка без `return` | нет в текущем коде, включено на будущее |
| `noFallthroughCasesInSwitch` | провал `case` | reducer — 14 веток |
| `noUnusedLocals` / `noUnusedParameters` | мёртвый код и параметры | неиспользуемый `settings` в `compose` |
| `noPropertyAccessFromIndexSignature` | доступ через точку к словарю | `dataset.theme` → `dataset["theme"]` |
| `noUncheckedSideEffectImports` | импорт без типов (`import "./x.css"`) | объявление `types/styles.d.ts` |
| `verbatimModuleSyntax` | смешение type/runtime импортов | `import type { … }` везде, где нужно |
| `forceConsistentCasingInFileNames` | регистр имён файлов | Windows-разработка |
| `moduleDetection: "force"` | файл без импортов трактуется как модуль | `types/styles.d.ts` |
| `allowJs: false` | новые JS-файлы не проходят мимо типов | весь код TS |

Осознанно оставлено `skipLibCheck: true`: типы HeroUI/React Aria объёмные, их внутренние ошибки не наши; наши файлы проверяются полностью. `isolatedModules` и `noEmit` — под Turbopack.

### Что пришлось поменять в модели типов

1. **Явные `undefined` для очищаемых полей.** `Doc.error`, `Message.phase`, `Message.meta`, `Message.feedback`, `MessageMeta.reason` объявлены как `?: T | undefined`. Это не ослабляет `exactOptionalPropertyTypes`: поле можно либо не передать, либо явно очистить — ровно то, что делает reducer.
2. **Индексация под проверкой.** `const [first] = hits; if (!first) return abstain(...)` вместо `hits[0]`; дефолт в деструктуризации `const [first = "", ...rest] = part.split("\n")`.
3. **Аргументы вместо ref.** `lib/ingest.ts` перестал принимать `RefObject<State>`: функции получают `settings`/`doc` аргументами. Это и строже по типам, и чище архитектурно (ингest не знает про состояние).
4. **Явные пропсы.** Где компонент сознательно получает `undefined`, пропсы объявлены `prop?: T | undefined`; где можно — условный спред (`{...(onNavigate ? { onClick } : {})}`).

## 4. ESLint

`eslint.config.mjs` (flat config):

- `eslint-config-next/core-web-vitals` — правила Next и React, ошибки Core Web Vitals;
- `eslint-config-next/typescript` — `typescript-eslint` recommended;
- свои правила: `@typescript-eslint/no-explicit-any: error`, `consistent-type-imports` (inline), `no-unused-vars` с игнором `_`, `no-console` (кроме warn/error), `eqeqeq: smart`, `prefer-const`, `no-var`;
- `eslint-config-prettier/flat` последним;
- игнор: `.next`, `node_modules`, `next-env.d.ts`, `notes`, `.shots`.

### Что нашёл линтер (и почему это ценно)

Next 16 включает правила React Compiler, которые поймали не стилистику, а реальные антипаттерны:

| Находка | Файл | Исправление |
|---|---|---|
| `setState` синхронно в эффекте | `SettingsView` | убрали транзиентный индикатор — сохранение и так автосохранением |
| `setState` в эффекте для «mounted» | `ThemeToggle` | `useHydrated` на `useSyncExternalStore` — канонический способ без мигания и без ошибки гидрации |
| Запись `ref.current` во время рендера | `store.tsx` | синхронизация ref в `useEffect` |
| Передача ref в фабрику при рендере | `store.tsx` + `ingest.ts` | фабрика получает аргументы, обёртки читают состояние в колбэках |
| Анонимный default export | `postcss.config.mjs` | именованный объект `config` |

Это важный результат: строгий линт подтвердил корректность паттерна гидратации темы и заставил разделить состояние/движок.

## 5. Prettier

`.prettierrc.json`: `printWidth: 120`, двойные кавычки, `semi`, `trailingComma: "all"`, `endOfLine: "lf"`, плагин Tailwind с `tailwindStylesheet: "./app/globals.css"` (v4-стиль, без `tailwind.config`).

Правила интеграции:
- форматируется только код (`app`, `components`, `hooks`, `lib`, конфиги, README); `notes/` не трогается, чтобы не ломать таблицы и ASCII-схемы;
- `.prettierignore` исключает `.next`, `node_modules`, `package-lock.json`, `AGENTS.md`, `next-env.d.ts`;
- сортировка Tailwind-классов автоматическая — в диффах больше нет «перестановок руками»;
- ESLint не спорит с Prettier (`eslint-config-prettier`).

Один прогон `prettier --write .` затронул 33 файла (в основном порядок классов и переносы), логика не менялась; после этого `npm run check` зелёный.

## 6. Команды и CI

```powershell
npm run typecheck     # tsc --noEmit
npm run lint          # eslint .
npm run lint:fix      # eslint . --fix
npm run format        # prettier --write .
npm run format:check  # prettier --check .
npm run check         # typecheck + lint + format:check
npm run build         # production-сборка
```

CI `.github/workflows/frontend.yml`: на push/PR с изменениями в `frontend/**` — `npm ci` → `typecheck` → `lint` → `format:check` → `build` на Node 22. Кэш npm по `frontend/package-lock.json`.

Рекомендации для редактора (VS Code): включить `editor.formatOnSave`, `editor.codeActionsOnSave: { "source.fixAll.eslint": "explicit" }`, расширения ESLint и Prettier. Тогда локально формат и автофиксы применяются без ручных команд.

## 7. Конвенции кода (закреплены инструментами)

1. Без комментариев; смысл — в именах и типах.
2. Имена функций 1–2 слова, файл — один компонент/модуль.
3. Доменные типы только в `lib/types.ts`; события — discriminated union (`StreamEvent`).
4. `any` запрещён; вместо `as` — проверки и сужение типов.
5. Type-only импорты обязательны (`consistent-type-imports` + `verbatimModuleSyntax`).
6. Опциональные поля, которые очищаются, объявляются `?: T | undefined`.
7. Ошибки внешнего мира (`catch`) сужаются через `instanceof Error`, без `as`.
8. Данные в компоненты приходят через props/hook; сеть — только в `lib/api.ts`.

## 8. Что дальше по качеству

1. **Тесты:** Vitest для `lib/text|search|answer|chunks` (чистые функции), Testing Library для `Answer`, `Message`, `PresetPicker`, Playwright-сценарии из `.shots` перенести в `e2e/` и запускать в CI (сейчас браузерные проверки ручные).
2. **Типизированный мок-сервер:** MSW с фикстурами по контракту `notes/06` — переключение мок/бэкенд одной переменной.
3. **`typescript-eslint` type-checked** конфиг (правила на промисы, `no-floating-promises`, `no-misused-promises`) — после стабилизации API.
4. **Запрет non-null assertion** (`!`) и `@ts-expect-error` без описания.
5. **Lint-staged + pre-commit** (husky) как быстрый барьер до CI.
6. **Бандл-анализ** и бюджет размера после подключения реального API.
