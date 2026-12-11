# 04. Стек фронтенда RAG-системы — как собрать без граблей (2026)

Дата проверки: **11.12.2026**. Проверялось на этой машине: npm registry (`registry.npmjs.org`), `create-next-app@16.5.1 --help`,
фактическая генерация проекта в пустой папке, официальные docs Next.js / Tailwind CSS / HeroUI / lucide.
Окружение: Windows, Node **26.13.1**, npm **11.20.0**, `pnpm` и `git` в PATH отсутствуют (проверено `Get-Command`).

Итог одной строкой: **Next.js 16.5.1 (App Router, Turbopack) + Tailwind CSS 4.3.3 (CSS-first, без tailwind.config.ts) +
HeroUI v3 `@heroui/react@3.2.9` + `@heroui/styles@3.2.9` + lucide-react 1.90.0**. HeroUI v2 ставим только как план B
(и там есть обязательный обходной путь для Tailwind v4). shadcn-style — план C.

> Термины: пользователь говорит «Next UI». Сейчас библиотека называется **HeroUI**. Пакет `@nextui-org/react`
> **официально помечен deprecated** (latest 2.6.11, в поле `deprecated` написано «Please use @heroui/react instead»).
> Не ставим `@nextui-org/*` вообще.

---

## 0. Сводная таблица версий (всё взято из npm registry 11.12.2026)

| Пакет | Latest в registry | Что берём в проект | Зачем |
|---|---|---|---|
| `next` | **16.5.1** | `16.5.1` | App Router, Route Handlers, Turbopack по умолчанию |
| `react` / `react-dom` | **19.3.1** | `19.3.1` / `19.3.1` | именно их ставит create-next-app 16.5.1 |
| `typescript` | **7.0.2** ⚠️ | **`5.9.3`** | TS 7 несовместим с `eslint-config-next@16.5.1` (peer: `>=4.8.4 <6.1.0`) |
| `tailwindcss` | **4.3.5** | `4.3.3` (как в шаблоне cna) | v4, CSS-first конфиг |
| `@tailwindcss/turbopack` | **4.3.5** | `4.3.3` (парой с `tailwindcss`) | Turbopack-лоадер Tailwind (так делает create-next-app 16.5.1) |
| `@tailwindcss/postcss` | **4.3.5** | только для webpack-ветки | классический PostCSS-путь |
| `@heroui/react` | **3.2.9** | `3.2.9` | HeroUI v3: компоненты, compound API, без провайдера |
| `@heroui/styles` | **3.2.9** | `3.2.9` | CSS/тема HeroUI v3 (Tailwind v4-нативный) |
| `@heroui/theme` | 2.4.26 | не нужен для v3 | это тема **v2** (плагин в tailwind.config) |
| `@nextui-org/react` | 2.6.11 (deprecated) | **никогда** | старое имя HeroUI |
| `react-aria` | 3.54.0 | `3.54.0` | peer HeroUI v3 |
| `react-aria-components` | 1.23.0 | `1.23.0` | peer HeroUI v3 |
| `@internationalized/date` | 3.12.4 | `3.12.4` | peer HeroUI v3 |
| `framer-motion` | 15.0.2 | **не нужен** | HeroUI v3 анимирует на CSS, v2 — да, требует |
| `lucide-react` | **1.90.0** | `1.90.0` | иконки, v1 (без брендовых иконок) |
| `react-markdown` | **10.1.0** | `10.1.0` | рендер markdown-ответов |
| `remark-gfm` | **4.0.1** | `4.0.1` | таблицы, footnotes (сноски!), tasklists |
| `rehype-highlight` | **7.0.2** | `7.0.2` | подсветка кода (highlight.js) |
| `highlight.js` | **11.12.0** | `11.12.0` | CSS-тема для подсветки |
| `@tailwindcss/typography` | 0.5.20 | `0.5.20` (опционально) | классы `prose` для markdown |
| `tailwind-merge` | 3.7.3 | `3.7.3` (опционально) | склейка классов |
| `clsx` | 2.1.1 | `2.1.1` (опционально) | условные классы |
| `zod` | 4.6.7 | `4.6.7` (опционально) | валидация тел API |
| `eslint` | 10.16.0 | `^10` (как ставит cna) | линт |
| `eslint-config-next` | 16.5.1 | `16.5.1` | конфиг Next |
| `@types/react` | 19.3.3 | `^19` | типы |
| `@types/react-dom` | 19.3.0 | `^19` | типы |
| `@types/node` | 26.6.12 | `^20` (как ставит cna) | типы Node |

`create-next-app@16.5.1` генерирует `package.json` с **точными** версиями `next/react/react-dom` (16.5.1 / 19.3.1 / 19.3.1),
`tailwindcss` и `@tailwindcss/turbopack` — **ровно 4.3.3** (не `^`), `typescript` — `^5`, `eslint` — `^10`.

### 0.1 Практическая проверка на этой машине (11.12.2026)

Собран одноразовый проект по схеме ниже (шаблон cna 16.5.1 + HeroUI v3 + lucide + markdown) — **всё собралось**:

1. `npm install` полного набора: `added 469 packages in 34s`, exit code 0. Были только предупреждения
   `npm warn ERESOLVE overriding peer dependency` (не ошибка; npm сам разрешил peer-диапазоны). `npm ls --depth=0`
   подтвердил ровно те версии, что в §6: `next@16.5.1`, `react@19.3.1`, `react-dom@19.3.1`, `tailwindcss@4.3.3`,
   `@tailwindcss/turbopack@4.3.3`, `@heroui/react@3.2.9`, `@heroui/styles@3.2.9`, `react-aria@3.54.0`,
   `react-aria-components@1.23.0`, `@internationalized/date@3.12.4`, `lucide-react@1.90.0`, `react-markdown@10.1.0`,
   `remark-gfm@4.0.1`, `rehype-highlight@7.0.2`, `highlight.js@11.12.0`, `typescript@5.9.3`, `eslint@10.16.0`,
   `@types/node@20.19.43`, `@types/react@19.3.3`, `@types/react-dom@19.3.0`.
2. `npm run build` (Turbopack, Cache Components + Partial Prefetching из шаблона) — **успех**:
   `✓ Compiled successfully in 398ms`, `Finished TypeScript`, статические страницы сгенерированы, `Route (app) ┌ ○ /`.
   То есть связка Next 16.5.1 + Tailwind 4.3.3 (@tailwindcss/turbopack) + `@heroui/styles` + HeroUI v3 + lucide +
   react-markdown/remark-gfm/rehype-highlight рабочая, конфликтов сборки нет.
3. Побочный, но важный факт: в release-notes HeroUI v3 показан `<Card.Body>`, а в реальном `@heroui/react@3.2.9`
   такого сабкомпонента **нет** — TypeScript даёт `TS2339: Property 'Body' does not exist`. Фактические сабкомпоненты
   `Card`: `Root, Header, Title, Description, Content, Footer`. Используйте **`<Card.Content>`** (см. §3.3 и §8, п. 23).

---

## 1. Next.js 16: версия, Node, создание проекта

### 1.1 Требования (проверено в docs и в registry)

- `next@16.5.1` → `engines.node: ">=20.9.0"`.
- Минимальный TypeScript — `5.1.0` (docs «Installation»), но реально **берите 5.9.x**: peer `eslint-config-next@16.5.1` —
  `typescript >=4.8.4 <6.1.0`.
- React для App Router — **19.3.1** (в `package.json` объявляем явно).
- Turbopack — **bundler по умолчанию** (`next dev` / `next build`). Webpack остаётся опцией: `next dev --webpack`,
  `next build --webpack`.
- `proxy.ts` вместо `middleware.ts` (Next 16), `params` в страницах/route handlers **асинхронные** (`await params`,
  `await ctx.params`), типы `LayoutProps<"/">`, `PageProps<...>`, `RouteContext<'/users/[id]'>` генерируются глобально.
- `next lint` больше не отдельная команда — линт через `eslint` CLI (в scaffold скрипт `"lint": "eslint"`).

### 1.2 Почему именно 16.5.1, а не «latest на удачу»

16.5.1 — stable (`dist-tags.latest`), canary 16.6.0. В registry также есть backport 15.5.29 — не нужен.
React Compiler в 16 стал stable, но включать его на хакатоне не обязательно (`--react-compiler` в cna, в шаблоне
по умолчанию **выключен**). Cache Components (`cacheComponents: true`) cna **включает** по умолчанию — см. грабли в §8.

### 1.3 create-next-app неинтерактивно

Полный список флагов (проверено `npx --yes create-next-app@latest --help`, версия 16.5.1):

```
--ts --tailwind --eslint --biome --app --src-dir --react-compiler --cache-components
--import-alias <prefix/*> --empty --use-npm --use-pnpm --use-yarn --use-bun
--skip-install --yes --disable-git --agents-md --no-agent-feedback --rspack
```

`--yes` = «взять сохранённые настройки или дефолты»; дефолт: TypeScript, Tailwind, ESLint, App Router, Turbopack,
alias `@/*`, `AGENTS.md`, Cache Components. При `--yes` + явных флагах интерактивных вопросов нет.

### 1.4 Главная грабля: папка уже существует и не пустая

**Проверено практически:** `frontend` содержит только пустую папку `notes/`, и cna всё равно отказывается:

```
The directory frontend contains files that could conflict:

  notes/

Either try using a new directory name, or remove the files listed above.
```

Exit code 1, проект не создаётся. cna 16.5.1 считает конфликтом **вообще любой** существующий элемент, включая пустые
подпапки. План действий (рекомендуемый, безопасный — ничего не теряется):

```powershell
# 1) временно убираем содержимое frontend (сейчас там только notes/)
New-Item -ItemType Directory C:\code\hackaton\hackaton\frontend\_hold -Force
Move-Item C:\code\hackaton\hackaton\frontend\notes C:\code\hackaton\hackaton\frontend\_hold\notes

# 2) генерируем проект в ставшую пустой папку
Set-Location C:\code\hackaton\hackaton\frontend
npx --yes create-next-app@latest . `
  --ts --tailwind --eslint --app `
  --import-alias "@/*" `
  --use-npm --skip-install --disable-git --no-agent-feedback --yes

# 3) возвращаем notes и убираем временную папку
Move-Item .\_hold\notes .\notes
Remove-Item .\_hold -Force

# 4) ставим зависимости
npm install
```

Альтернатива (если страшно трогать `frontend`): сгенерировать в соседнюю папку и скопировать содержимое:

```powershell
Set-Location C:\code\hackaton\hackaton
npx --yes create-next-app@latest scaffold-tmp --ts --tailwind --eslint --app --import-alias "@/*" --use-npm --skip-install --disable-git --no-agent-feedback --yes
robocopy .\scaffold-tmp .\frontend /E /XD .git notes
Remove-Item .\scaffold-tmp -Recurse -Force
```

Третья альтернатива — ручная установка (docs «Manual installation»): `npm i next@latest react@latest react-dom@latest`
+ создать `app/layout.tsx`, `app/page.tsx`, `app/globals.css`, `tsconfig.json`, `postcss.config.mjs`/turbopack-правило
руками. Дольше и легче ошибиться — для хакатона лучше cna.

### 1.5 Что именно создаёт cna 16.5.1 (проверено, вывод реального запуска)

`package.json` (важно: Tailwind подключается Turbopack-лоадером, `postcss.config.mjs` **не создаётся**):

```json
{
  "name": "frontend",
  "version": "0.1.0",
  "private": true,
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start",
    "lint": "eslint"
  },
  "dependencies": {
    "next": "16.5.1",
    "react": "19.3.1",
    "react-dom": "19.3.1"
  },
  "devDependencies": {
    "@tailwindcss/turbopack": "4.3.3",
    "@types/node": "^20",
    "@types/react": "^19",
    "@types/react-dom": "^19",
    "eslint": "^10",
    "eslint-config-next": "16.5.1",
    "tailwindcss": "4.3.3",
    "typescript": "^5"
  }
}
```

`next.config.ts`:

```ts
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
```

`app/globals.css` (стартовый, потом дописываем HeroUI):

```css
@import "tailwindcss";

:root {
  --background: #ffffff;
  --foreground: #171717;
}

@theme inline {
  --color-background: var(--background);
  --color-foreground: var(--foreground);
  --font-sans: var(--font-geist-sans);
  --font-mono: var(--font-geist-mono);
}
```

`tsconfig.json`: `target ES2017`, `module esnext`, `moduleResolution bundler`, `jsx react-jsx`, `paths { "@/*": ["./*"] }`,
`plugins [{ "name": "next" }]`, include `.next/types/**/*.ts`, `.next/dev/types/**/*.ts`.
`app/layout.tsx` использует `next/font/google` (Geist) и сигнатуру `LayoutProps<"/">`.
Также cna создаёт `AGENTS.md`, `eslint.config.mjs`, `.gitignore`, `README.md`, `public/`.
Git не инициализируется при `--disable-git` (а `git` на этой машине вообще не установлен — это нормально).

---

## 2. Tailwind CSS v4 — CSS-first, без `tailwind.config.ts`

### 2.1 Установка в Next 16 (два легальных пути)

**Путь A — Turbopack-лоадер (то, что делает create-next-app 16.5.1, рекомендуем):**

```powershell
npm install -D tailwindcss@4.3.3 @tailwindcss/turbopack@4.3.3
```

`@tailwindcss/turbopack` — отдельный пакет-лоадер (latest 4.3.5). В `next.config.ts` он подключён правилом
`turbopack.rules["*.css"].loaders`, `postcss.config.mjs` не нужен. `tailwindcss` и лоадер держим **одной версии**.

**Путь B — PostCSS (нужен только если работаете webpack’ом `--webpack` или ставите Tailwind руками без cna):**

```powershell
npm install -D tailwindcss@4.3.5 @tailwindcss/postcss@4.3.5 postcss@8.5.34
```

`postcss.config.mjs`:

```js
const config = {
  plugins: {
    "@tailwindcss/postcss": {},
  },
};
export default config;
```

Turbopack **тоже умеет** PostCSS-конфиги (docs: PostCSS configs `postcss.config.*` поддерживаются), но cna сознательно
выбрал более быстрый лоадер. Для HeroUI v3 оба варианта рабочие; главное — не завести два разных Tailwind одновременно.

### 2.2 Точка входа CSS

```css
@import "tailwindcss";
```

Это заменяет `@tailwind base/components/utilities` из v3. `@import` обязан идти **первым** — иначе HeroUI/Tailwind
сломаются (см. §3).

### 2.3 Конфиг — прямо в CSS

```css
@import "tailwindcss";

/* токены: цвета, шрифты, брейкпоинты, easing */
@theme {
  --font-display: "Geist", ui-sans-serif, system-ui, sans-serif;
  --breakpoint-3xl: 120rem;
  --color-brand-500: oklch(0.62 0.19 253);
  --ease-snappy: cubic-bezier(0.2, 0, 0, 1);
}

/* вариант dark по классу, а не по prefers-color-scheme */
@custom-variant dark (&:where(.dark, .dark *));

/* свой утилит-класс, работает с hover:/lg: и т.д. */
@utility tab-4 {
  tab-size: 4;
}

/* плагины v3-экосистемы подключаются директивой @plugin */
@plugin "@tailwindcss/typography";
```

Доступные директивы v4 (docs «Functions and directives»): `@import`, `@theme`, `@source`, `@utility`, `@variant`,
`@custom-variant`, `@apply`, `@reference`, `@plugin`, `@config`. Функции: `--alpha()`, `--spacing()`, `theme()` (deprecated).

### 2.4 `tailwind.config.ts` в v4

- Основной путь — **CSS-first**. JS-конфиг v4 **не подхватывает автоматически**.
- Если он зачем-то нужен (например, плагин HeroUI v2), его надо **явно** подключить:
  ```css
  @import "tailwindcss";
  @config "../../tailwind.config.ts";
  ```
- В `@config`-режиме **не работают** `corePlugins`, `safelist`, `separator`. Safelist в v4 — `@source inline("...")`.
- `content` в v4 отсутствует: автодетект файлов проекта (node_modules игнорируется). Классы из внешней библиотеки,
  которые Tailwind не увидел, добавляются `@source "../node_modules/@my/lib";`.
- Плагины v3 (`@tailwindcss/forms`, `@tailwindcss/typography`) подключаются **не** в config, а так: `@plugin "@tailwindcss/typography";`.
- `@apply` и `@variant` в отдельных CSS-модулях/<style> требуют `@reference "tailwindcss";` (или `@reference "../app.css";`).

### 2.5 Итоговый `app/globals.css` для нашего стека

```css
@import "tailwindcss";      /* ОБЯЗАТЕЛЬНО первым */
@import "@heroui/styles";   /* HeroUI v3 — сразу после Tailwind */

@custom-variant dark (&:where(.dark, .dark *));

@theme inline {
  --font-sans: var(--font-geist-sans);
  --font-mono: var(--font-geist-mono);
}

/* точечные глобальные правки компонентов HeroUI (BEM-классы) */
@layer components {
  .button--primary {
    @apply font-semibold tracking-wide;
  }
}
```

Без `@tailwindcss/typography` класс `prose` не появится — если планируете `prose` для ответов LLM, добавьте
`@plugin "@tailwindcss/typography";` отдельной строкой после импортов.

---

## 3. NextUI → HeroUI: v2 vs v3 и как правильно ставить

### 3.1 Что сейчас с пакетами

- `@nextui-org/react@2.6.11` — **deprecated**, переименован в `@heroui/react`. Не использовать.
- HeroUI **v2** — линия `@heroui/react@2.8.10` (последняя, март 2026), пакеты `@heroui/theme@2.4.26`,
  `@heroui/system@2.4.28`, `@heroui/button@2.2.32` и т.д. Требует `framer-motion` (peer `>=11.5.6 || >=12`),
  `HeroUIProvider` в корне, Tailwind-плагин `heroui()` из `@heroui/theme` в `tailwind.config.ts`.
- HeroUI **v3** — stable, объявлена в марте 2026, latest `@heroui/react@3.2.9` (опубликована 08.12.2026),
  пакет стилей `@heroui/styles@3.2.9`. Peer-зависимости v3: `react >=19`, `react-dom >=19`, `tailwindcss >=4.0.0`,
  `react-aria ^3.54.0`, `react-aria-components ^1.23.0`, `@internationalized/date ^3.12.4`. `framer-motion` не нужен.

### 3.2 Почему для нашего проекта — HeroUI v3, а не v2

| | HeroUI v2 (2.8.10) | HeroUI v3 (3.2.9) |
|---|---|---|
| Tailwind | v3 штатно; v4 — «с оговорками» (плагин в JS-конфиге + `@config`) | **v4 нативно** (`@heroui/styles`, CSS-first) |
| Provider | `<HeroUIProvider>` обязателен | **не нужен** |
| Анимации | framer-motion (лишняя зависимость, JS-рантайм) | CSS-transitions, зависимостей нет |
| API | плоские пропсы (`<Card title=... />`) | compound (`<Card><Card.Header/>...`) |
| Стили | `@heroui/theme` + tailwind.config | `@heroui/styles` — обычный CSS-импорт |
| React 19 | ok | ok (требуется) |
| Импорт компонентов | `@heroui/react` | `@heroui/react` и subpath `@heroui/react/button` |

v2 + Tailwind v4 — рабочая, но хрупкая комбинация: без `@config` в CSS плагин не грузится → «стили не применяются»;
в интернете много решений через `@source`/`content`, которые к v4 уже не относятся. Для Next 16 + Turbopack это лишний
риск на хакатоне. **Рекомендация: v3.**

### 3.3 Установка HeroUI v3 (проверено по docs и registry)

```powershell
npm i @heroui/styles@3.2.9 @heroui/react@3.2.9
npm i react-aria@3.54.0 react-aria-components@1.23.0 @internationalized/date@3.12.4
```

Последнюю строку npm поставит и сам как peer-зависимости, но лучше зафиксировать явно в `package.json`.
`tailwind-variants` — это **транзитивная** зависимость `@heroui/styles`, отдельно ставить не обязательно.
`@gravity-ui/icons` в примерах docs — это их выбор для демо; мы используем `lucide-react`, дополнительная иконка-библиотека
не нужна.

Подключение (официальный quick start v3):

```css
/* app/globals.css */
@import "tailwindcss";
@import "@heroui/styles";
```

Порядок важен: `tailwindcss` строго первым, `@heroui/styles` — после. Никакого `HeroUIProvider`, никакого
`tailwind.config.ts`, никаких `content`-путей для HeroUI не требуется. `@heroui/styles` сам подтягивает `tailwindcss`
базу, компонентные стили, тему (oklch-переменные) и `tw-animate-css`.

Компонент:

```tsx
import { Button, Card } from "@heroui/react";

export function Example() {
  return (
    <Card>
      <Card.Header>
        <Card.Title>RAG</Card.Title>
        <Card.Description>Ответ по документам</Card.Description>
      </Card.Header>
      <Card.Content>
        <Button variant="primary" onPress={() => {}}>
          Спросить
        </Button>
      </Card.Content>
    </Card>
  );
}
```

Проверено по типам установленного `@heroui/react@3.2.9`: у `Card` есть `Root`, `Header`, `Title`, `Description`,
`Content`, `Footer`. **`Card.Body` не существует** (в release-notes пример с `Card.Body` — устаревший/ошибочный).
Это тот случай, когда надо смотреть `.d.ts` установленного пакета, а не только docs: `node_modules/@heroui/react/dist/components/card/index.d.ts`.

Особенности API v3, которые важно знать заранее:
- compound-компоненты (`Card.Header`, `Modal.Dialog`, `Select.Trigger`), а **не** `title`/`description` пропсами;
- события — `onPress`, а не `onClick` (a11y);
- `className` поддерживается и может быть **функцией** состояния (`className={({ isPressed }) => ...}`);
- состояния стилизуются data-атрибутами (`[data-hovered="true"]`, `[data-pressed]`, `[data-entering]`);
- тёмная тема — класс `.dark` или `[data-theme="dark"]` на `<html>` (значения CSS-переменных подменяются);
- BEM-классы (`.button`, `.button--primary`, `.button--lg`) можно переопределять глобально в `@layer components`;
- granular imports: `import { Button } from "@heroui/react/button";`
- селективный CSS (если нужен минимальный бандл):

```css
@import "tailwindcss";
@import "@heroui/styles/utilities";
@import "@heroui/styles/variants";
@import "@heroui/styles/themes/default" layer(theme);
@import "@heroui/styles/components/button.css" layer(components);
@import "@heroui/styles/components/card.css" layer(components);
```

### 3.4 План B: HeroUI v2 (только если v3 категорически не подходит)

Если всё же нужны компоненты v2, на Tailwind v4 и Next 16 обязателен такой обход:

1. `npm i @heroui/react@2.8.10 @heroui/theme@2.4.26 framer-motion@15.0.2`
2. `tailwind.config.ts`:
   ```ts
   import type { Config } from "tailwindcss";
   import { heroui } from "@heroui/theme";

   export default {
     content: [
       "./app/**/*.{js,ts,jsx,tsx,mdx}",
       "./components/**/*.{js,ts,jsx,tsx,mdx}",
       "./node_modules/@heroui/theme/dist/**/*.{js,ts,jsx,tsx}", // критично для v2
     ],
     plugins: [heroui()],
   } satisfies Config;
   ```
3. `app/globals.css`:
   ```css
   @import "tailwindcss";
   @config "../../tailwind.config.ts"; /* без этой строки плагин heroui не загрузится */
   ```
4. `<HeroUIProvider>` в `app/layout.tsx` (клиентский провайдер).
5. Известные проблемы v2 + v4: «стили есть в dev, нет в build»/«нет стилей вообще» из-за незагруженного плагина,
   конфликты content-путей, необходимость чистить `.next` после правок конфига. На Turbopack Next 16 v2 не проверялась
   на этом проекте — риск высокий.

### 3.5 План C (если хочется минимум магии)

shadcn-style: `@radix-ui/react-*` (например, `@radix-ui/react-dialog@1.3.4`, `@radix-ui/react-slot@1.5.3`) +
`class-variance-authority@0.7.1` + `tailwind-merge@3.7.3` + `clsx@2.1.1` + свои компоненты на Tailwind v4. Плюс — полный
контроль и никаких peer-конфликтов; минус — больше кода писать руками. HeroUI v3 выигрывает по скорости для хакатона.

---

## 4. lucide-react 1.90.0

- Latest — **1.90.0** (major 1.x; раньше была 0.x). Peer: React 16–19. `sideEffects: false` → tree-shaking работает.
- Что изменилось в v1 (release notes / migration guide):
  - **удалены все брендовые иконки** (GitHub, Figma, Slack, Gitlab, Chrome, Discord и т.п.) — при их использовании
    будет ошибка импорта; для брендов берите официальные SVG / Simple Icons;
  - убран UMD-билд (только ESM + CJS), пакет стал заметно меньше (по данным релиза ~11.4 MB → ~1 MB gzip);
  - есть `lucide-react/dynamic` и `lucide-react/icons/*` для динамических/точечных импортов.
- Импорт и tree-shaking:

```tsx
import { Send, Paperclip, FileText, Search, Sparkles } from "lucide-react";

<Send className="size-4" aria-hidden />
```

Именованный импорт из корня с современным бандлером (Turbopack) нормально tree-shake’ится: каждый значок — отдельный
модуль с `sideEffects: false`. Если очень важны единицы килобайт — импорт из subpath:
`import Send from "lucide-react/dist/esm/icons/send";` (нестабильный путь, лучше не надо) или `lucide-react/icons`.
Динамические имена: `import { DynamicIcon } from "lucide-react/dynamic";` (тянет иконки лениво, но требует маппинга
kebab-case имён).
- Не импортировать `import * as Icons from "lucide-react"` — это тянет весь набор.
- Бандл: иконки ~0.5–2 КБ вклад каждая после минификации; 20 тематических иконок ≈ 10–30 КБ, для RAG-UI это не проблема.

---

## 5. Паттерны RAG-UI на этом стеке

### 5.1 Протокол стриминга: SSE поверх `ReadableStream` (без внешних SDK)

Route Handler `app/api/chat/route.ts`:

```ts
// app/api/chat/route.ts
import type { NextRequest } from "next/server";

export const maxDuration = 60; // секунды; стрим обрывается по лимиту

type Msg = { role: "user" | "assistant"; content: string };
type Body = { messages: Msg[] };

export async function POST(req: NextRequest) {
  const { messages } = (await req.json()) as Body;
  const encoder = new TextEncoder();

  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const send = (event: string, data: unknown) => {
        controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      };

      try {
        send("start", { id: crypto.randomUUID() });

        // Здесь вместо мока — ваш backend/LLM. Пример: fetch к внешнему API.
        const answer = "Ответ RAG-системы со ссылкой на документ [^1].\n\n[^1]: doc-42, стр. 3";
        for (const chunk of answer.match(/[\s\S]{1,10}/g) ?? []) {
          await new Promise((r) => setTimeout(r, 25));
          send("token", { delta: chunk });
        }

        send("citations", {
          sources: [{ id: "doc-42", title: "Отчёт.pdf", page: 3, url: "/api/files/doc-42#page=3" }],
        });
        send("done", {});
      } catch (e) {
        send("error", { message: e instanceof Error ? e.message : "unknown error" });
      } finally {
        controller.close();
      }
    },
    cancel() {
      // клиент отключился — здесь можно прервать upstream-fetch
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      "Connection": "keep-alive",
      "X-Accel-Buffering": "no", // если потом поставите nginx — не буферизовать
    },
  });
}
```

Важно:
- Route Handlers **не кэшируются по умолчанию** (docs Next 16) — для POST это и не нужно;
- при включённых **Cache Components** (`cacheComponents: true`) **нельзя** экспортировать `export const dynamic` —
  хендлер и так выполняется на запрос; стрим работает;
- `maxDuration` ограничивает стрим; для долгих «агентских» задач Next советует background jobs — на хакатоне не нужно;
- при использовании SPA-прокси/nginx добавьте `X-Accel-Buffering: no` и `Cache-Control: no-transform`, иначе ответ
  придёт «одним куском» в конце.

Альтернатива — plain-text stream (`Content-Type: text/plain; charset=utf-8`, отдаём только дельты). Проще клиент, но
нельзя передать citations/ошибки отдельными событиями. Для RAG берите SSE.

### 5.2 Клиентский хук (fetch + `ReadableStream`, без `ai`/`@ai-sdk/react`)

```tsx
// lib/rag/use-rag-chat.ts
"use client";

import { useCallback, useRef, useState } from "react";

export type Source = { id: string; title: string; page?: number; url?: string };
type Msg = { role: "user" | "assistant"; content: string };

export function useRagChat() {
  const [answer, setAnswer] = useState("");
  const [sources, setSources] = useState<Source[]>([]);
  const [status, setStatus] = useState<"idle" | "streaming" | "error">("idle");
  const abortRef = useRef<AbortController | null>(null);

  const send = useCallback(async (text: string, history: Msg[] = []) => {
    abortRef.current?.abort();
    const abort = new AbortController();
    abortRef.current = abort;
    setStatus("streaming");
    setAnswer("");
    setSources([]);

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: [...history, { role: "user", content: text }] }),
        signal: abort.signal,
      });
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";

      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value;

        const parts = buffer.split("\n\n");
        buffer = parts.pop() ?? ""; // хвост оставляем до следующего чанка

        for (const part of parts) {
          const event = /^event: (.*)$/m.exec(part)?.[1] ?? "message";
          const data = /^data: (.*)$/m.exec(part)?.[1];
          if (!data) continue;
          const payload = JSON.parse(data) as
            | { delta: string }
            | { sources: Source[] }
            | { message: string };

          if (event === "token" && "delta" in payload) {
            setAnswer((prev) => prev + payload.delta);
          } else if (event === "citations" && "sources" in payload) {
            setSources(payload.sources);
          } else if (event === "error" && "message" in payload) {
            throw new Error(payload.message);
          }
        }
      }
      setStatus("idle");
    } catch (e) {
      if (!abort.signal.aborted) setStatus("error");
    }
  }, []);

  return { answer, sources, status, send, cancel: () => abortRef.current?.abort() };
}
```

Грабли клиента: не парсить SSE «на каждый чанк по `\n\n` без буфера» (граница события может разрезаться);
`TextDecoderStream` есть во всех современных браузерах, запасной вариант — `TextDecoder` с `{ stream: true }`;
не забывать `AbortController` (кнопка «Стоп»); `setAnswer(prev => prev + delta)` — не `answer + delta` из замыкания.

### 5.3 Оптимистичный UI для истории сообщений

Для сообщений чата проще собственный state + `useOptimistic` в связке с `startTransition`/`useActionState`:

```tsx
"use client";
import { startTransition, useOptimistic, useState } from "react";

type Message = { id: string; role: "user" | "assistant"; content: string; pending?: boolean };

const [messages, setMessages] = useState<Message[]>([]);
const [optimisticMessages, addOptimistic] = useOptimistic(
  messages,
  (state, next: Message) => [...state, next],
);

function onSubmit(text: string) {
  startTransition(async () => {
    addOptimistic({ id: `tmp-${Date.now()}`, role: "user", content: text, pending: true });
    // затем стрим: по завершении setMessages(prev => [...prev, user, assistant])
  });
}
```

Замечание: `useOptimistic` рассчитан на Server Actions/`startTransition`; для чистого fetch-стрима можно не усложнять и
держать два массива (`history` + `streamingAnswer`). Для RAG-демо важнее не «красивый optimistic», а стабильный стрим.

### 5.4 Drag & drop загрузка файлов (нативно, без лишних зависимостей)

```tsx
"use client";
import { useRef, useState } from "react";

export function Dropzone({ onFiles }: { onFiles: (files: File[]) => void }) {
  const [drag, setDrag] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        onFiles(Array.from(e.dataTransfer.files));
      }}
      onClick={() => inputRef.current?.click()}
      className={drag ? "border-accent bg-accent/10 ..." : "border-default ..."}
    >
      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".pdf,.docx,.txt,.md"
        className="hidden"
        onChange={(e) => onFiles(Array.from(e.target.files ?? []))}
      />
      Перетащите документы сюда
    </div>
  );
}
```

Обязательно: `e.preventDefault()` и в `onDragOver`, и в `onDrop` (иначе браузер откроет файл); очищать `input.value`
после выбора, чтобы повторный выбор того же файла срабатывал; валидировать размер/тип **и на клиенте, и на сервере**.
`react-dropzone@20.2.1` (peer React >=18) — если нужен зрелый API (accept/лимиты/превью), но для хакатона нативных
обработчиков достаточно.

Отправка на сервер:

```ts
// client
const fd = new FormData();
files.forEach((f) => fd.append("files", f));
const res = await fetch("/api/upload", { method: "POST", body: fd });
```

```ts
// app/api/upload/route.ts
export async function POST(req: Request) {
  const form = await req.formData();
  const files = form.getAll("files").filter((f): f is File => f instanceof File);
  if (files.length === 0) return Response.json({ error: "no files" }, { status: 400 });
  // TODO: сохранить/распарсить; вернуть документы и метаданные
  return Response.json({ documents: files.map((f) => ({ name: f.name, size: f.size, type: f.type })) });
}
```

Для больших файлов Next docs советуют не читать `formData()` целиком, а стримить `request.body` к месту назначения
(BFF-паттерн: «send the File as the request body, not FormData»). На хакатоне с mock-backend достаточно `formData()`.

### 5.5 Markdown-рендер ответов + подсветка кода

```tsx
// components/chat/answer-markdown.tsx
"use client";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";
import "highlight.js/styles/github-dark.css";

export function AnswerMarkdown({ text }: { text: string }) {
  return (
    <div className="prose prose-invert max-w-none break-words">
      <Markdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[[rehypeHighlight, { detect: true, ignoreMissing: true }]]}
        components={{
          a: ({ node, ...props }) => <a {...props} target="_blank" rel="noreferrer noopener" />,
        }}
      >
        {text}
      </Markdown>
    </div>
  );
}
```

Грабли `react-markdown` 10.x:
- **проп `className` удалён** — класс вешается на обёртку (`<div className="prose">`), не на `<Markdown>`;
- пакет ESM-only — в Next App Router это нормально, но не тяните его в CommonJS-скрипты;
- `rehype-raw` (HTML в markdown) **не подключать** для ответов LLM — XSS; `react-markdown` по умолчанию безопасен;
- если нужен `prose` — включите `@plugin "@tailwindcss/typography";` в CSS;
- `components` даёт кастомизацию тегов, `node` надо вырезать из пропсов (иначе React ругается на лишний проп).

Производительность стрима: **не рендерить markdown на каждый токен**. Рекомендация: держать «сырую» строку в ref,
обновлять state раз в 40–80 мс (или `useDeferredValue`), а `AnswerMarkdown` оборачивать в `React.memo`. Подсветку кода
дорого пересчитывать на каждом чанке — можно включать `rehypeHighlight` только после `done` (флаг `isStreaming`).

### 5.6 Сноски/цитаты в ответах

`remark-gfm` **поддерживает footnotes** (`[^1]`) — это самый дешёвый способ сделать цитаты:

```
Ответ опирается на регламент[^1] и приложение[^2].

[^1]: «Регламент.pdf», стр. 3.
[^2]: «Приложение.docx», раздел 2.
```

Тогда `react-markdown` + `remark-gfm` сам отрисует `<sup>`-ссылки и секцию footnotes внизу. Можно дополнительно
застилизовать в CSS:

```css
.footnotes {
  @apply mt-4 border-t border-default pt-2 text-sm text-muted;
}
[data-footnote-ref] {
  @apply text-accent no-underline;
}
```

Альтернатива (для «красивых чипов» цитат): не использовать footnotes, а просить модель вставлять маркеры формата
`[[doc-42:3]]`, затем в `components.p`/`components.li` заменять их на кликабельные `<CitationChip source={...} />`
по регулярке. Плюс — полный контроль, минус — надо аккуратно разрезать текст между тегами. Для демо быстрее footnotes.

---

## 6. Итоговый `package.json`

Точные версии, проверенные в registry 11.12.2026. `@tailwindcss/turbopack` и `tailwindcss` — одна пара версий (4.3.3,
как в шаблоне cna); при желании обновите обе до 4.3.5.

```json
{
  "name": "frontend",
  "version": "0.1.0",
  "private": true,
  "scripts": {
    "dev": "next dev",
    "build": "next build",
    "start": "next start",
    "lint": "eslint",
    "lint:fix": "eslint --fix",
    "typecheck": "tsc --noEmit",
    "verify": "npm run typecheck && npm run build"
  },
  "dependencies": {
    "@heroui/react": "3.2.9",
    "@heroui/styles": "3.2.9",
    "@internationalized/date": "3.12.4",
    "class-variance-authority": "0.7.1",
    "clsx": "2.1.1",
    "highlight.js": "11.12.0",
    "lucide-react": "1.90.0",
    "next": "16.5.1",
    "react": "19.3.1",
    "react-aria": "3.54.0",
    "react-aria-components": "1.23.0",
    "react-dom": "19.3.1",
    "react-markdown": "10.1.0",
    "rehype-highlight": "7.0.2",
    "remark-gfm": "4.0.1",
    "tailwind-merge": "3.7.3",
    "zod": "4.6.7"
  },
  "devDependencies": {
    "@tailwindcss/typography": "0.5.20",
    "@tailwindcss/turbopack": "4.3.3",
    "@types/node": "^20",
    "@types/react": "^19",
    "@types/react-dom": "^19",
    "eslint": "^10",
    "eslint-config-next": "16.5.1",
    "tailwindcss": "4.3.3",
    "typescript": "5.9.3"
  }
}
```

Пояснения:
- `zod`, `clsx`, `tailwind-merge`, `cva` — не обязательны для HeroUI v3; оставлены для своих обёрток/валидации,
  можно выкинуть, чтобы не тащить лишнее.
- `@types/node` cna ставит `^20`; latest 26.6.12 — при желании можно `^26`, но `^20` проверен шаблоном и достаточен.
- `typescript` — **строго 5.9.3** (не `^5`, чтобы не прилетел TS 7 в будущем; и не 7.x — см. грабли).
- `framer-motion` отсутствует осознанно: HeroUI v3 его не требует.

Если нужен **PostCSS/webpack-путь**, в devDependencies добавляются:

```json
{
  "@tailwindcss/postcss": "4.3.5",
  "postcss": "8.5.34",
  "tailwindcss": "4.3.5"
}
```

(и `next.config.ts` без `turbopack.rules`, `postcss.config.mjs` — из §2.1).

Установка (PowerShell):

```powershell
Set-Location C:\code\hackaton\hackaton\frontend
npm install
npm ls tailwindcss @heroui/react react next
```

---

## 7. Структура папок `app/` и где держать mock

```
frontend/
├─ app/
│  ├─ layout.tsx                 # root layout: <html lang="ru" class="dark">, шрифт, globals.css
│  ├─ globals.css                # @import "tailwindcss"; @import "@heroui/styles"; @theme ...
│  ├─ page.tsx                   # редирект/лендинг
│  ├─ (chat)/                    # route group: URL не меняет
│  │  └─ chat/
│  │     ├─ page.tsx             # чат RAG (client shell)
│  │     └─ loading.tsx
│  ├─ (knowledge)/
│  │  └─ documents/
│  │     └─ page.tsx             # список/загрузка документов
│  └─ api/
│     ├─ chat/route.ts           # POST: SSE-стрим
│     ├─ upload/route.ts         # POST: приём файлов
│     └─ documents/route.ts      # GET/DELETE: mock-каталог
├─ components/
│  ├─ chat/
│  │  ├─ chat-panel.tsx
│  │  ├─ message-bubble.tsx
│  │  ├─ answer-markdown.tsx
│  │  └─ source-list.tsx
│  ├─ upload/dropzone.tsx
│  └─ ui/                        # обёртки над HeroUI
├─ lib/
│  ├─ rag/
│  │  ├─ types.ts                # Source, ChatMessage, ChatEvent
│  │  └─ use-rag-chat.ts         # клиентский хук стрима
│  ├─ mocks/
│  │  ├─ documents.ts            # mock-документы
│  │  └─ answers.ts              # mock-ответы + citations
│  └─ utils.ts                   # cn() = twMerge(clsx(...))
├─ public/
├─ next.config.ts
├─ eslint.config.mjs
├─ tsconfig.json
└─ package.json
```

Правила:
- route groups `(chat)`/`(knowledge)` — только группировка layout’ов, на URL не влияют (`/chat`, `/documents`);
- `route.ts` не может лежать в одном сегменте с `page.tsx`;
- mock-данные — в `lib/mocks/`, импортировать их **только из route handlers/RSC** (не из клиентских компонентов, чтобы
  не утащить весь мок-набор в бандл); клиенту отдавать через `/api/documents`;
- `"use client"` ставить на минимальных листьях (composer, markdown, dropzone), страницы остаются RSC;
- `params`/`searchParams` в страницах — асинхронные (`await params`).

---

## 8. Известные баги, грабли и «что НЕ делать»

1. **`create-next-app` отказывается работать в непустой папке** — проверено: даже пустая `notes/` = конфликт, exit 1.
   Обход в §1.4 (временно убрать содержимое).
2. **`pnpm`/`git` отсутствуют на машине** (Node 26.13.1 + npm 11.20.0, `Get-Command` нашёл только `node`/`npm`).
   Либо используйте npm (cna `--use-npm`), либо `npm i -g pnpm@latest` и `--use-pnpm`.
3. **TypeScript 7 не ставить.** Latest = 7.0.2, но `eslint-config-next@16.5.1` требует `typescript >=4.8.4 <6.1.0`,
   а typescript-eslint тоже капит `<6.1`. Итог: `npm install` с TS 7 → конфликт peer/линт не работает. Берите **5.9.3**.
4. **Cache Components включены шаблоном** (`cacheComponents: true`). Следствия: нельзя `export const dynamic` в route
   handlers; страницы с `cookies()`/`headers()`/`fetch` требуют Suspense-границ, иначе ошибка/билд-ошибка. Для хакатона
   самый простой путь — если начались непонятные ошибки, удалите `cacheComponents: true` из `next.config.ts`
   (стрим-чату это не нужно).
5. **HeroUI v2 + Tailwind v4**: без `@config "../../tailwind.config.ts"` плагин `heroui()` не загружается → «нет стилей».
   Не лечить это `@source`-костылями из статей для v3. Мы v2 не берём.
6. **Нельзя смешивать HeroUI v2 и v3** в одном проекте (`@heroui/theme` 2.x рядом с `@heroui/styles` 3.x — конфликт
   стилей/классов). И нельзя ставить `@nextui-org/react` — deprecated.
7. **Порядок CSS-импортов**: `@import "tailwindcss";` обязан быть первым, `@import "@heroui/styles";` — сразу после.
   Перестановка ломает переменные темы и preflight.
8. **`tailwind.config.ts` в v4 не читается сам** — только через `@config`. `content`/`safelist`/`corePlugins` из v3-конфига
   в v4 не работают (safelist → `@source inline()`).
9. **`@apply`/`@variant` в CSS-модулях и `<style>`** падают без `@reference "tailwindcss";` (или `@reference` на главный CSS).
10. **Кэш `.next`**: после правок `globals.css`, `next.config.ts` или установки HeroUI стили могут не обновиться.
    Лечение: остановить dev, `Remove-Item -Recurse -Force .next`, запустить заново.
11. **Стрим «приходит одним куском»** — проверяйте `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`,
    и что клиент читает `res.body` потоком, а не `await res.text()`.
12. **SSE-парсер без буфера** — событие может разрезаться между чанками; всегда храните хвост и режьте по `\n\n`.
13. **`react-markdown` 10**: нет пропа `className`, ESM-only; не подключать `rehype-raw` для недоверенного текста;
    рендер на каждый токен = лаги (троттлинг/`useDeferredValue`/`memo`).
14. **lucide v1**: брендовых иконок больше нет (GitHub/Figma/Slack/…). Если в макете есть — берите SVG из бренд-гайдов.
15. **Не импортировать всю библиотеку иконок** (`import * as Icons`), не тянуть `react-syntax-highlighter` + `highlight.js`
    одновременно: выберите один способ подсветки (`rehype-highlight` + CSS темы — самый лёгкий).
16. **Не использовать `middleware.ts`** в Next 16 — файл называется `proxy.ts`.
17. **`next lint` удалён** — `npm run lint` должен вызывать `eslint` (в scaffold так и есть).
18. **Node 26**: требование Next — `>=20.9.0`, формально всё ок. Если на Node 26 появятся странные ошибки Turbopack/нативных
    модулей — проверьте на Node 22/24 LTS (на этой машине альтернативная версия не проверялась).
19. **PowerShell**: если `npm.ps1`/`npx.ps1` блокируются политикой — `Set-ExecutionPolicy -Scope Process Bypass`
    в текущем окне. Для curl в PowerShell используйте `curl.exe` (алиас `curl` — это `Invoke-WebRequest`).
20. **Не коммитить `node_modules`, `.next`, `.env*.local`** (cna кладёт `.gitignore`, git на машине не установлен —
    инициализируйте позже или попросите `git init`).
21. **Не ставить `server-only`-моки в клиентские компоненты** — утечёт весь mock и секреты (если появятся).
22. **Не использовать `useEffect`-fetch для первичных данных**, если данные можно отдать из RSC/route handler — меньше
    водопадов и мигания.
23. **`Card.Body` из release-notes HeroUI v3 не существует** в `@heroui/react@3.2.9` — TS выдаёт
    `TS2339: Property 'Body' does not exist`. Реальные сабкомпоненты: `Card.Root/Header/Title/Description/Content/Footer`.
    Такие расхождения docs↔код проверяйте по `.d.ts` в `node_modules/@heroui/react/dist/components/<name>/index.d.ts`.
24. **`npm warn ERESOLVE overriding peer dependency` при установке** — это предупреждения, не ошибка (у нас install
    завершился exit 0, build прошёл). Но если после установки `npm ls` показывает дубли/`invalid`, фиксируйте версии
    точнее (без `^`) — в §6 версии уже точные.

---

## 9. Команды для Windows PowerShell

```powershell
# окружение
node -v                      # v26.13.1 (нужно >=20.9.0)
npm -v                       # 11.20.0
npm config get registry      # https://registry.npmjs.org/

# если PowerShell блокирует npm.ps1
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# создать проект (папка ДОЛЖНА быть пустой; см. §1.4)
Set-Location C:\code\hackaton\hackaton\frontend
npx --yes create-next-app@latest . --ts --tailwind --eslint --app --import-alias "@/*" --use-npm --skip-install --disable-git --no-agent-feedback --yes

# поставить зависимости
npm install

# dev-сервер (Turbopack по умолчанию) — http://localhost:3000
npm run dev

# проверка типов и production-сборка
npm run typecheck
npm run build
npm run start

# линт
npm run lint

# чистая пересборка (лечит «стили не применились»)
Remove-Item -Recurse -Force .next
npm run build

# проверка версий из registry (PowerShell, JSON парсится напрямую)
Invoke-RestMethod https://registry.npmjs.org/next/latest | Select-Object version
Invoke-RestMethod https://registry.npmjs.org/@heroui%2freact/latest | Select-Object version
Invoke-RestMethod https://registry.npmjs.org/tailwindcss/latest | Select-Object version

# проверить, что в дереве одна версия Tailwind и правильный HeroUI
npm ls tailwindcss
npm ls @heroui/react @heroui/styles @nextui-org/react

# проверить стрим из консоли (curl.exe, не алиас curl)
curl.exe -N -X POST http://localhost:3000/api/chat `
  -H "Content-Type: application/json" `
  --data-raw '{\"messages\":[{\"role\":\"user\",\"content\":\"привет\"}]}'
```

Сборка считается успешной, если:
- `npm run build` завершился без ошибок, в выводе есть `Route (app)` и роуты `/api/chat`, `/api/upload`;
- `npm run dev` отдаёт страницу без «Unhandled Runtime Error»;
- в браузере кнопка HeroUI имеет стили (не «голый» текст): значит `@heroui/styles` подключён, Tailwind скомпилировался;
- `curl.exe -N` печатает события по мере поступления, а не всё в конце.

---

## 10. Чек-лист интеграции

- [ ] Папка `frontend` очищена (содержимое `notes/` временно убрано), `create-next-app` отработал без конфликтов.
- [ ] `notes/` возвращена на место, в `package.json` есть `next 16.5.1`, `react/react-dom 19.3.1`.
- [ ] `typescript` — 5.9.3 (НЕ 7.x), `eslint-config-next` — 16.5.1.
- [ ] `tailwindcss` и `@tailwindcss/turbopack` — пара одной версии (4.3.3), `next.config.ts` содержит правило
      `turbopack.rules["*.css"]` с лоадером.
- [ ] `app/globals.css` начинается с `@import "tailwindcss";` и сразу за ним `@import "@heroui/styles";`.
- [ ] Установлены `@heroui/react@3.2.9`, `@heroui/styles@3.2.9`, `react-aria@3.54.0`, `react-aria-components@1.23.0`,
      `@internationalized/date@3.12.4`.
- [ ] Нет `@nextui-org/*`, нет `framer-motion`, нет `HeroUIProvider`, нет `tailwind.config.ts` с плагином heroui.
- [ ] `<html lang="ru" class="dark" ...>` (или `data-theme="dark"`), HeroUI-кнопка на странице отрисовывается со стилями.
- [ ] `lucide-react@1.90.0`: иконки берутся именованным импортом, брендовых иконок нет.
- [ ] Route handler `app/api/chat/route.ts` отдаёт `text/event-stream`, `ReadableStream`, `Cache-Control: no-cache, no-transform`.
- [ ] Клиент читает стрим через `res.body` + `TextDecoderStream`, есть буфер и `AbortController`.
- [ ] `maxDuration` задан; при включённых Cache Components нет `export const dynamic`.
- [ ] Markdown: `react-markdown@10.1.0` + `remark-gfm@4.0.1` + `rehype-highlight@7.0.2` + CSS `highlight.js`;
      рендер не на каждый токен (троттлинг/memo).
- [ ] Сноски `[^1]` работают (remark-gfm), либо реализованы свои чипы цитат.
- [ ] Drag&drop: `preventDefault` на `dragover`/`drop`, `input type=file` с `accept`, повторный выбор того же файла работает.
- [ ] `npm run typecheck` и `npm run build` проходят; `.next` при проблемах чистится.
- [ ] Mock-данные в `lib/mocks/`, наружу — только через `/api/*`.
- [ ] README/notes обновлены, версии зафиксированы (без `^` для `next`, `react`, HeroUI, Tailwind-пары).

---

## 11. Источники (проверено 11.12.2026)

- npm registry (все версии/peer/deprecated): `https://registry.npmjs.org/<package>/latest`,
  `https://registry.npmjs.org/@heroui%2freact`, `https://registry.npmjs.org/@tailwindcss%2fturbopack/latest`.
- Next.js Installation (Node 20.9, cna-флаги, `--yes`, Turbopack default): https://nextjs.org/docs/app/getting-started/installation
- Next.js Route Handlers (кеш, streaming): https://nextjs.org/docs/app/getting-started/route-handlers
- Next.js `route.js` reference (Streaming, `maxDuration`, RouteContext): https://nextjs.org/docs/app/api-reference/file-conventions/route
- Next.js Turbopack (PostCSS поддержан, loaders, webpack-фолбэк): https://nextjs.org/docs/app/api-reference/turbopack
- Next.js 16 / upgrade to 16 (Node, TS, Turbopack stable, proxy.ts): https://nextjs.org/blog/next-16 ,
  https://nextjs.org/docs/app/guides/upgrading/version-16
- Tailwind CSS v4 + Next.js: https://tailwindcss.com/docs/installation/framework-guides/nextjs
- Tailwind CSS v4 Functions and directives (`@theme`, `@custom-variant`, `@plugin`, `@config`, `@source`):
  https://tailwindcss.com/docs/functions-and-directives
- Tailwind CSS v4 Theme variables: https://tailwindcss.com/docs/theme
- HeroUI v3 Quick Start (React 19+, Tailwind v4, два импорта CSS): https://heroui.com/docs/react/getting-started/quick-start
- HeroUI v3 release notes (compound API, без провайдера, CSS-анимации, BEM, селективные импорты):
  https://heroui.com/docs/react/releases/v3-0-0
- HeroUI v3 Styling (className, data-атрибуты, BEM, tailwind-variants): https://heroui.com/docs/react/getting-started/styling
- HeroUI v2 (для плана B): https://v2.heroui.com ; известная проблема Tailwind v4 + v2:
  https://stackoverflow.com/questions/79525271/styling-of-heroui-with-nextjs-is-not-working
- lucide-react migration v0 → v1 (удаление брендовых иконок): https://lucide.dev/guide/react/migration
- lucide-react npm: https://www.npmjs.com/package/lucide-react
- react-markdown 10 (API, className, безопасность): https://github.com/remarkjs/react-markdown
- remark-gfm 4 (footnotes, tables, tasklists): https://github.com/remarkjs/remark-gfm
- @heroui/styles README (структура CSS, темы, селективные импорты): https://www.npmjs.com/package/@heroui/styles
- @tailwindcss/turbopack usage (next.config rules): https://www.npmjs.com/package/@tailwindcss/turbopack

---

## 12. Что осталось проверить руками после генерации

1. ~~Полный `npm run build` с HeroUI v3~~ — **уже проверено** (см. §0.1): install 469 пакетов и `next build` прошли,
   стек компилируется. Осталось прогнать то же самое в реальной папке `frontend` после генерации.
2. Что «голый» `<Button>` из `@heroui/react` получает стили именно в **production**-сборке (dev обычно показывает раньше;
   если нет — чистить `.next`, проверять порядок CSS-импортов). В проверочном билде CSS-импорт `@heroui/styles`
   компилируется без ошибок.
3. Что SSE-стрим не буферизуется в браузере (Network → EventStream) и корректно отменяется кнопкой «Стоп».
4. Кросс-браузерность `TextDecoderStream` (Chrome/Edge/Firefox/Safari 16.4+ — по docs Next это поддерживаемые).
5. Прогон на Node 22/24 LTS, если появится (на машине сейчас Node 26.13.1; формально требование `>=20.9.0` выполнено).
6. UI-проверка тёмной темы HeroUI (`class="dark"` / `data-theme="dark"` на `<html>`) и переопределений BEM-классов.
