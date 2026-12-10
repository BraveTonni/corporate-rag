# HeroUI v3 — точный справочник по компонентам

> Проект: Next.js 16 + Tailwind v4 + `@heroui/react@3.2.9` + `@heroui/styles@3.2.9`.
> Всё в этом файле проверено по **фактически опубликованному пакету 3.2.9** (типы `.d.ts`), а не по памяти о v2 и не по пересказам.
> Не угадывай пропсы — открывай таблицу ниже или локальные доки из пакета (см. «Где смотреть первоисточник»).

---

## 0. Где смотреть первоисточник (самое важное)

С версии 3.2.9 **документация едет внутри npm-пакета**. После `pnpm install` в проекте появляется:

```
frontend/node_modules/@heroui/react/docs/llms.txt              # карта всех доков
frontend/node_modules/@heroui/react/docs/components/*.md      # страница на каждый компонент
frontend/node_modules/@heroui/react/docs/guides/*.md          # theming / colors / dark-mode / styling
frontend/node_modules/@heroui/react/dist/components/<name>/index.d.ts   # ИСТИНА по API
frontend/node_modules/@heroui/styles/dist/themes/default/variables.css  # все CSS-переменные
frontend/node_modules/@heroui/styles/dist/themes/shared/theme.css       # мост в Tailwind (@theme inline)
frontend/node_modules/@heroui/styles/dist/components/*.css              # BEM-классы и data-атрибуты
```

Порядок доверия:

1. `dist/components/<name>/index.d.ts` — типы (истина).
2. `docs/components/<name>.md` — примеры и таблицы API (совпадает с версией пакета).
3. Этот файл — выжимка для быстрого написания кода.

Официальный сайт: `https://heroui.com/docs/react/components/<name>`. GitHub-доки лежат **в ветке `v3`**, не в `main`:
`https://raw.githubusercontent.com/heroui-inc/heroui/v3/apps/docs/content/docs/en/react/components/button.mdx`.
Путь `main/apps/docs/...` даёт 404 — не трать на него время.

---

## 1. Быстрый старт в нашем проекте

### 1.1 CSS (единственное обязательное подключение)

`app/globals.css`:

```css
@import "tailwindcss";
@import "@heroui/styles";

/* дальше — свои токены и правки, см. раздел 5 */
```

Порядок важен: `tailwindcss` первым, `@heroui/styles` вторым.
`@heroui/styles` сам объявляет слои: `@layer theme, base, components, utilities;` — поэтому ваши правки в `@layer components`/`@layer theme` лягут предсказуемо.

### 1.2 Провайдера НЕТ

```tsx
// ❌ ТАК НЕ НАДО — это HeroUI v2
import { HeroUIProvider } from "@heroui/react";
<HeroUIProvider><App /></HeroUIProvider>
```

В v3 **нет `HeroUIProvider`**, нет `@heroui/theme`, нет `framer-motion` в зависимостях.
Единственное «провайдерское», что есть — `<Toast.Provider />` (раздел 3.8), он нужен только для тостов.

### 1.3 Про `"use client"`

Компоненты HeroUI — клиентские (построены на React Aria Components). Правило: если файл использует `useState`, обработчики (`onPress`, `onChange`), контролируемые пропсы или хуки — ставь `"use client"` в первой строке. Чисто визуальные, «глупые» куски (`<Card>`, `<Chip>`, `<Badge>`, `<Separator>`, `<Skeleton>`) рендерятся и без него.

### 1.4 peer-зависимости

`@heroui/react@3.2.9` требует как peers: `react >= 19`, `react-dom >= 19`, `react-aria ^3.54`, `react-aria-components ^1.23`, `@internationalized/date ^3.12.4`, `tailwindcss >= 4`.
Если TypeScript или сборка ругается на `react-aria-components` — их надо доставить явно.

### 1.5 Иконки

Примеры в официальных доках используют `@gravity-ui/icons`. **У нас установлен `lucide-react`** — бери иконки оттуда, синтаксис тот же (`<Plus className="size-4" />`).
В самом HeroUI есть 15 встроенных иконок (экспорт из `@heroui/react`): `IconChevronDown`, `IconChevronUp`, `IconChevronLeft`, `IconChevronRight`, `IconPlus`, `IconMinus`, `IconSearch`, `IconCalendar`, `CloseIcon`, `ExternalLinkIcon`, `InfoIcon`, `WarningIcon`, `DangerIcon`, `SuccessIcon`, `CircleDashedIcon`.

---

## 2. Общие правила API (действуют для всех компонентов)

| Правило | Как выглядит | Пример |
|---|---|---|
| Составные компоненты | части через точку, а не «умные» пропсы | `<Card.Header>`, `<Modal.Body>` |
| Стилизация | `className` (+ `style`) | `<Button className="rounded-full" />` |
| Состояния | `is*`-пропсы | `isDisabled`, `isPending`, `isInvalid`, `isSelected` |
| Событие нажатия | `onPress`, **не** `onClick` | `<Button onPress={...}>` |
| Значение | `value` / `defaultValue` / `onChange` | `<Slider value={x} onChange={setX}>` |
| Коллекции | `selectedKeys` / `onSelectionChange` / `disabledKeys` / `onAction` | `<Dropdown.Menu onAction={...}>` |
| Подпись/описание/ошибка | отдельные компоненты `Label`, `Description`, `FieldError` | см. 3.2 |
| Доступность | `aria-label` обязателен, если нет видимого текста | `<Button isIconOnly aria-label="Ещё">` |
| Переопределение DOM | `render` (проп-функция), а не `as` | `<Button render={(p) => <a {...p} />}>` |
| Render-props | `children`/`className` могут быть функциями | `<Button>{({isPending}) => ...}` |

Ключевое отличие от v2: **нет плоских пропов вида `startContent`, `endContent`, `label`, `description`, `errorMessage`, `color`, `radius`**. Всё это либо `children`-композиция, либо отдельные подкомпоненты.

---

## 3. Компоненты

### 3.1 Button и кнопочное семейство

#### Button

```tsx
import { Button } from "@heroui/react";

export function Example() {
  return (
    <Button variant="primary" size="md" onPress={() => console.log("pressed")}>
      Сохранить
    </Button>
  );
}
```

**Варианты (`variant`), по умолчанию `primary`:**
`primary` · `secondary` · `tertiary` · `outline` · `ghost` · `danger` · `danger-soft`

**Размеры (`size`), по умолчанию `md`:** `sm` · `md` · `lg`

**Ключевые пропсы:**

| Проп | Тип | По умолчанию | Что делает |
|---|---|---|---|
| `variant` | `'primary' \| 'secondary' \| 'tertiary' \| 'outline' \| 'ghost' \| 'danger' \| 'danger-soft'` | `'primary'` | Визуальный стиль |
| `size` | `'sm' \| 'md' \| 'lg'` | `'md'` | Размер |
| `fullWidth` | `boolean` | `false` | Растянуть на 100% ширины |
| `isDisabled` | `boolean` | `false` | Отключить |
| `isPending` | `boolean` | `false` | Состояние загрузки (`pointer-events: none`) |
| `isIconOnly` | `boolean` | `false` | Кнопка-иконка (квадратная) |
| `onPress` | `(e: PressEvent) => void` | — | Клик/тап/Enter |
| `children` | `ReactNode \| (values: ButtonRenderProps) => ReactNode` | — | Контент или render-prop |
| `render` | `DOMRenderFunction` | — | Подменить DOM-элемент |

**События:** `onPress` (основное), плюс наследуются все пропсы React Aria Button (`onPressStart`, `onPressEnd`, `onPressChange`, `onFocus`, `onBlur`).

**Render props:** `isPending`, `isPressed`, `isHovered`, `isFocused`, `isFocusVisible`, `isDisabled`.

**Особенности:**
- Загрузка делается через `isPending` + render-prop, а не `isLoading`:

  ```tsx
  "use client";

  import { Button, Spinner } from "@heroui/react";
  import { UploadCloud } from "lucide-react";
  import { useState } from "react";

  export function UploadButton() {
    const [isLoading, setLoading] = useState(false);

    return (
      <Button
        isPending={isLoading}
        onPress={() => {
          setLoading(true);
          setTimeout(() => setLoading(false), 2000);
        }}
      >
        {({ isPending }) => (
          <>
            {isPending ? <Spinner color="current" size="sm" /> : <UploadCloud className="size-4" />}
            {isPending ? "Загрузка..." : "Загрузить"}
          </>
        )}
      </Button>
    );
  }
  ```
- Иконка + текст — просто `children` подряд, без `startContent`.
- Кастомные варианты — через `tv({ extend: buttonVariants })` (см. раздел 6.4).
- Внутри `<ButtonGroup>` у кнопок убирается pressed-масштаб.

#### IconButton — **компонента нет**

В v3 отдельного `IconButton` не существует. Замена:

```tsx
import { Button } from "@heroui/react";
import { Ellipsis } from "lucide-react";

export function IconOnly() {
  return (
    <Button isIconOnly aria-label="Ещё" variant="tertiary" size="sm">
      <Ellipsis className="size-4" />
    </Button>
  );
}
```

`aria-label` **обязателен** — иначе кнопка безымянная для скринридера.

#### ButtonGroup

```tsx
import { Button, ButtonGroup } from "@heroui/react";

export function Group() {
  return (
    <ButtonGroup variant="tertiary">
      <Button>Назад</Button>
      <Button>
        <ButtonGroup.Separator />
        Далее
      </Button>
    </ButtonGroup>
  );
}
```

- `variant`: `'primary' | 'secondary' | 'tertiary' | 'ghost' | 'danger'` (⚠️ **без** `outline` и `danger-soft`);
- `size`: `'sm' | 'md' | 'lg'`; `orientation`: `'horizontal' | 'vertical'` (по умолчанию `horizontal`); `fullWidth`; `isDisabled`.
- Разделитель — `<ButtonGroup.Separator />` внутри каждой кнопки, **кроме первой**.
- Пропсы группы передаются через контекст **только прямым детям**; вложенные в `Modal`/`Dropdown` кнопки их не получат.
- Отдельная кнопка может перебить `isDisabled={false}`.

#### CloseButton

```tsx
import { CloseButton } from "@heroui/react";

export function Example() {
  return <CloseButton aria-label="Закрыть" onPress={() => {}} />;
}
```

`variant` только `"default"`; `children` по умолчанию `<CloseIcon />`; `isDisabled`, `onPress`.

#### ToggleButton / ToggleButtonGroup

```tsx
"use client";

import { ToggleButton, ToggleButtonGroup } from "@heroui/react";
import { Bold, Italic } from "lucide-react";

export function Formatting() {
  return (
    <ToggleButtonGroup aria-label="Форматирование" selectionMode="multiple">
      <ToggleButton isIconOnly aria-label="Жирный" id="bold">
        <Bold className="size-4" />
      </ToggleButton>
      <ToggleButton isIconOnly aria-label="Курсив" id="italic">
        <ToggleButtonGroup.Separator />
        <Italic className="size-4" />
      </ToggleButton>
    </ToggleButtonGroup>
  );
}
```

`selectionMode`: `"single" | "multiple" | "none"`; размеры `sm|md|lg`.

---

### 3.2 Поля ввода: TextField, Input, TextArea, InputGroup + Label/Description/FieldError

Это самая частая ловушка v3: **`Input` — низкоуровневый `<input>`, без лейбла и валидации.** Лейбл, описание и ошибка — отдельные компоненты внутри `TextField`.

#### TextField (главный контейнер поля)

```tsx
"use client";

import { Description, FieldError, Input, Label, TextField } from "@heroui/react";
import { useState } from "react";

export function EmailField() {
  const [value, setValue] = useState("");
  const isInvalid = value.length > 0 && !value.includes("@");

  return (
    <TextField
      className="w-full max-w-64"
      isInvalid={isInvalid}
      isRequired
      name="email"
      type="email"
      value={value}
      onChange={setValue}
    >
      <Label>Email</Label>
      <Input placeholder="you@example.com" />
      <Description>Мы не передаём адрес третьим лицам.</Description>
      <FieldError>Введите корректный email</FieldError>
    </TextField>
  );
}
```

**Пропсы:** `variant` (`"primary" | "secondary"`, по умолчанию `"primary"`), `fullWidth`, `id`, `render`.
**Валидация:** `isRequired`, `isInvalid`, `validate: (value: string) => ValidationError | true | null | undefined`, `validationBehavior: 'native' | 'aria'` (по умолчанию `'native'`), `validationErrors: string[]` (серверные ошибки).
**Значение:** `value`, `defaultValue`, `onChange: (value: string) => void`.
**Состояние:** `isDisabled`, `isReadOnly`.
**Форма:** `name`, `type`, `autoFocus` — ⚠️ `name` и `type` задаются **на `TextField`**, а не на `Input`.
**Ар:** `aria-label`, `aria-labelledby`, `aria-describedby`, `aria-details`.

**Анатомия:**

```tsx
<TextField>
  <Label />
  <Input />          {/* или <TextArea /> */}
  <Description />
  <FieldError />
</TextField>
```

**Render props** (`children`/`className`/`style`-функции): `isDisabled`, `isInvalid`, `isReadOnly`, `isRequired`, `isFocusWithin`, `isFocusVisible` (`isFocused` — deprecated).

#### Input (примитив)

```tsx
import { Input } from "@heroui/react";

export function Example() {
  return <Input aria-label="Имя" className="w-64" placeholder="Введите имя" type="text" />;
}
```

Принимает **все стандартные атрибуты `<input>`** плюс:

| Проп | Тип | По умолчанию |
|---|---|---|
| `type` | `string` | `"text"` |
| `value` / `defaultValue` | `string` | — |
| `onChange` | `(e: React.ChangeEvent<HTMLInputElement>) => void` | — |
| `placeholder` | `string` | — |
| `disabled` / `readOnly` / `required` | `boolean` | `false` |
| `name` | `string` | — |
| `autoComplete` | `string` | — |
| `maxLength` / `minLength` / `pattern` | `number`/`number`/`string` | — |
| `min` / `max` / `step` | `number \| string` | — |
| `fullWidth` | `boolean` | `false` |
| `variant` | `"primary" \| "secondary"` | `"primary"` |

⚠️ Нет `size`, нет `label`, нет `isInvalid` — это всё на `TextField`.

#### TextArea (примитив)

```tsx
import { TextArea } from "@heroui/react";

export function Example() {
  return (
    <TextArea
      aria-label="Комментарий"
      className="h-32 w-96"
      placeholder="Расскажите о задаче..."
      rows={4}
    />
  );
}
```

Все атрибуты `<textarea>` плюс `rows` (по умолчанию `3`), `cols`, `wrap: 'soft' | 'hard'`, `fullWidth`, `variant: "primary" | "secondary"`.
Для валидации оборачивается в `TextField`.

#### InputGroup (иконки/кнопки внутри поля)

```tsx
"use client";

import { InputGroup, Label, TextField } from "@heroui/react";
import { Mail } from "lucide-react";

export function EmailGroup() {
  return (
    <TextField className="w-full max-w-[280px]" name="email">
      <Label>Email</Label>
      <InputGroup>
        <InputGroup.Prefix>
          <Mail className="size-4 text-muted" />
        </InputGroup.Prefix>
        <InputGroup.Input placeholder="name@email.com" />
        <InputGroup.Suffix />
      </InputGroup>
    </TextField>
  );
}
```

Части: `InputGroup.Root` (= `InputGroup`), `InputGroup.Input`, `InputGroup.TextArea`, `InputGroup.Prefix`, `InputGroup.Suffix`.
Пропсы: `variant` (`"primary" | "secondary"`), `fullWidth`, `id`, `role` (`'group' | 'region' | 'presentation'`, по умолчанию `'group'`), `aria-*`.

#### Label

```tsx
import { Input, Label } from "@heroui/react";

export function Standalone() {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor="name" isRequired>
        Имя
      </Label>
      <Input className="w-64" id="name" placeholder="Введите имя" />
    </div>
  );
}
```

`htmlFor`, `isRequired` (добавляет звёздочку), `isDisabled`, `isInvalid`.
Внутри `TextField` `htmlFor` не нужен — связывание автоматическое.

#### Description

```tsx
import { Description, Input, Label } from "@heroui/react";

export function WithHint() {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor="email">Email</Label>
      <Input aria-describedby="email-description" id="email" />
      <Description id="email-description">Только рабочий адрес.</Description>
    </div>
  );
}
```

Рендерится со `slot="description"`. Внутри `TextField` — просто `<Description>...</Description>` без `id`.

#### FieldError

Показывает ошибку, когда родительское поле `isInvalid`. `children`: `ReactNode | ((validation: ValidationResult) => ReactNode)`.
Внутри `TextField` можно писать просто `<FieldError />` — возьмёт сообщение из `validate`/`validationErrors`.

#### ErrorMessage (низкоуровневый, для не-форм)

Для `TagGroup`, `Calendar` и прочих коллекций. То же, что `FieldError`, но с `slot="errorMessage"`:

```tsx
<TagGroup>
  <Label>Категории</Label>
  <TagGroup.List>{/* ... */}</TagGroup.List>
  <ErrorMessage>Выберите хотя бы одну</ErrorMessage>
</TagGroup>
```

#### Form

```tsx
"use client";

import { Button, Description, FieldError, Form, Input, Label, TextField } from "@heroui/react";

export function SignupForm() {
  return (
    <Form
      className="flex w-96 flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        const data = Object.fromEntries(new FormData(e.currentTarget));
        console.log(data);
      }}
    >
      <TextField isRequired name="password" type="password" minLength={8}>
        <Label>Пароль</Label>
        <Input placeholder="Минимум 8 символов" />
        <Description>Строчные и заглавные буквы</Description>
        <FieldError />
      </TextField>
      <Button type="submit">Создать аккаунт</Button>
    </Form>
  );
}
```

Пропсы: `action`, `method` (`'get' | 'post'`), `encType`, `target`, `onSubmit`, `onReset`, `onInvalid`, `validationBehavior` (`'native' | 'aria'`, по умолчанию `'native'`), `validationErrors` (серверные, по имени поля), `aria-label`/`aria-labelledby`.

#### Fieldset

```tsx
import { Fieldset, Form, Input, Label, TextField } from "@heroui/react";

export function Grouped() {
  return (
    <Form>
      <Fieldset>
        <Fieldset.Legend>Профиль</Fieldset.Legend>
        <Fieldset.Group className="flex flex-col gap-3">
          <TextField name="name">
            <Label>Имя</Label>
            <Input />
          </TextField>
        </Fieldset.Group>
        <Fieldset.Actions>{/* кнопки */}</Fieldset.Actions>
      </Fieldset>
    </Form>
  );
}
```

Части: `Fieldset.Legend`, `Fieldset.Group`, `Fieldset.Actions`. `disabled` на `Fieldset` выключает всё внутри, включая React-Aria-примитивы.
⚠️ В доках `FieldGroup` фигурирует как **именованный экспорт** и равен `Fieldset.Group` — оба варианта валидны.

#### NumberField

```tsx
import { Label, NumberField } from "@heroui/react";

export function Quantity() {
  return (
    <NumberField className="w-full max-w-64" defaultValue={1} minValue={1} maxValue={99} name="qty">
      <Label>Количество</Label>
      <NumberField.Group>
        <NumberField.DecrementButton />
        <NumberField.Input className="w-[120px]" />
        <NumberField.IncrementButton />
      </NumberField.Group>
    </NumberField>
  );
}
```

Пропсы: `value`, `defaultValue`, `onChange: (value: number | undefined) => void`, `minValue`, `maxValue`, `step` (по умолчанию `1`), `formatOptions`, `locale`, `variant` (`"primary" | "secondary"`), `fullWidth`, + вся группа валидации/состояний как у `TextField`.

#### SearchField

```tsx
import { Label, SearchField } from "@heroui/react";

export function Search() {
  return (
    <SearchField name="search" onClear={() => {}} onSubmit={(value) => console.log(value)}>
      <Label>Поиск</Label>
      <SearchField.Group>
        <SearchField.SearchIcon />
        <SearchField.Input className="w-[280px]" placeholder="Поиск..." />
        <SearchField.ClearButton />
      </SearchField.Group>
    </SearchField>
  );
}
```

Дополнительно к `TextField`-пропсам: `onSubmit: (value: string) => void` (Enter), `onClear: () => void`, `variant`, `fullWidth`. Части: `SearchField.Group`, `SearchField.Input`, `SearchField.SearchIcon`, `SearchField.ClearButton`.

---

### 3.3 Select, ListBox

#### Select

```tsx
"use client";

import { Label, ListBox, Select } from "@heroui/react";
import { useState } from "react";

export function StateSelect() {
  const [state, setState] = useState<string | null>("florida");

  return (
    <Select className="w-[256px]" placeholder="Выберите штат" value={state} onChange={setState}>
      <Label>Штат</Label>
      <Select.Trigger>
        <Select.Value />
        <Select.ClearButton />
        <Select.Indicator />
      </Select.Trigger>
      <Select.Popover>
        <ListBox>
          <ListBox.Item id="florida" textValue="Florida">
            Florida
            <ListBox.ItemIndicator />
          </ListBox.Item>
          <ListBox.Item id="texas" textValue="Texas">
            Texas
            <ListBox.ItemIndicator />
          </ListBox.Item>
        </ListBox>
      </Select.Popover>
    </Select>
  );
}
```

**Ключевые пропсы `Select`:**

| Проп | Тип | По умолчанию |
|---|---|---|
| `placeholder` | `string` | `'Select an item'` |
| `selectionMode` | `"single" \| "multiple"` | `"single"` |
| `value` / `defaultValue` | `Key \| Key[] \| null` | — |
| `onChange` | `(value: Key \| Key[] \| null) => void` | — |
| `onClear` | `() => void` | — |
| `isOpen` / `defaultOpen` / `onOpenChange` | `boolean` / `boolean` / `(isOpen: boolean) => void` | — |
| `disabledKeys` | `Iterable<Key>` | — |
| `isDisabled` | `boolean` | — |
| `isRequired` / `isInvalid` | `boolean` | — |
| `name` / `autoComplete` | `string` | — |
| `fullWidth` | `boolean` | `false` |
| `variant` | `"primary" \| "secondary"` | `"primary"` |

**Анатомия:** `Label` → `Select.Trigger` (`Select.Value`, `Select.ClearButton`, `Select.Indicator`) → `Description` → `Select.Popover` → `ListBox`/`ListBox.Item` (+`ListBox.Section`) .

**Особенности:**
- У `Select` **нет пропа `size`** и **нет `items`-режима через плоские пропсы** — опции задаются `<ListBox.Item>`.
- `Select.ClearButton` — это `span` (не кнопка), чтобы не вкладывать `<button>` в `<button>`; сам прячется, когда ничего не выбрано.
- `selectedKeys`/`onSelectionChange` — НЕ у `Select`; у него `value`/`onChange`.
- Режим `multiple` возвращает `Key[]`.

#### ListBox (сам по себе, не только в Select)

```tsx
import { Description, Label, ListBox } from "@heroui/react";

export function Users() {
  return (
    <ListBox aria-label="Пользователи" className="w-[220px]" selectionMode="single">
      <ListBox.Item id="1" textValue="Bob">
        <Label>Bob</Label>
        <Description>bob@heroui.com</Description>
        <ListBox.ItemIndicator />
      </ListBox.Item>
    </ListBox>
  );
}
```

Пропсы: `selectionMode` (`"none" | "single" | "multiple"`, по умолчанию `"single"`), `selectedKeys`, `defaultSelectedKeys`, `onSelectionChange`, `disabledKeys`, `onAction`, `variant` (`"default" | "danger"`), `aria-label`/`aria-labelledby`.
`ListBox.Item`: `id`, `textValue`, `isDisabled`, `variant` (`"default" | "danger"`), `render`.
`ListBox.Section` + `Header` — группы. `ListBox.ItemIndicator` — галочка выбора.

---

### 3.4 Dropdown (+ низкоуровневый Menu)

```tsx
"use client";

import { Button, Dropdown, Label } from "@heroui/react";

export function ActionsMenu() {
  return (
    <Dropdown>
      <Button aria-label="Действия" variant="secondary">
        Действия
      </Button>
      <Dropdown.Popover>
        <Dropdown.Menu onAction={(key) => console.log(key)}>
          <Dropdown.Item id="new" textValue="Новый файл">
            <Label>Новый файл</Label>
          </Dropdown.Item>
          <Dropdown.Item id="copy" textValue="Копировать ссылку">
            <Label>Копировать ссылку</Label>
          </Dropdown.Item>
          <Dropdown.Item id="delete" textValue="Удалить" variant="danger">
            <Label>Удалить</Label>
          </Dropdown.Item>
        </Dropdown.Menu>
      </Dropdown.Popover>
    </Dropdown>
  );
}
```

**Пропсы Dropdown:** `isOpen`, `defaultOpen`, `onOpenChange`, `trigger: "press" | "longPress"` (по умолчанию `"press"`), `className`.
**`Dropdown.Popover`:** `placement` — 22 значения (`"bottom" | "bottom left" | "bottom right" | "bottom start" | "bottom end" | "top" | ... | "end bottom"`), по умолчанию `"bottom"`; + все пропсы Popover.
**`Dropdown.Menu`:** `selectionMode` (`"single" | "multiple" | "none"`, по умолчанию `"none"`), `selectedKeys`, `defaultSelectedKeys`, `onSelectionChange`, `disabledKeys`, `onAction`.
**`Dropdown.Item`:** `id`, `textValue`, `variant` (`"default" | "danger"`), `children`/render-prop.
**`Dropdown.ItemIndicator`:** `type: "checkmark" | "dot"`.
**`Dropdown.Section`**, **`Dropdown.SubmenuTrigger`**, **`Dropdown.SubmenuIndicator`**, **`Dropdown.Trigger`** — остальные части.

Анатомия с разделами/подменю:

```tsx
<Dropdown>
  <Dropdown.Trigger><Button /></Dropdown.Trigger>
  <Dropdown.Popover>
    <Dropdown.Menu>
      <Dropdown.Item><Label /><Description /><Kbd slot="keyboard" /></Dropdown.Item>
      <Separator />
      <Dropdown.Section>
        <Header />
        <Dropdown.Item />
      </Dropdown.Section>
      <Dropdown.SubmenuTrigger>
        <Dropdown.Item>
          <Label />
          <Dropdown.SubmenuIndicator />
        </Dropdown.Item>
        <Dropdown.Popover>
          <Dropdown.Menu><Dropdown.Item /></Dropdown.Menu>
        </Dropdown.Popover>
      </Dropdown.SubmenuTrigger>
    </Dropdown.Menu>
  </Dropdown.Popover>
</Dropdown>
```

**Menu как отдельный компонент:** в пакете есть `Menu`, `MenuItem`, `MenuSection` — это низкоуровневые обёртки над React Aria. Отдельной страницы в доках у них нет; **используй `Dropdown.*`**, а `Menu` бери только если нужен голый menu-primitive.

---

### 3.5 Checkbox, CheckboxGroup, Radio, RadioGroup, Switch, Slider

#### Checkbox

```tsx
import { Checkbox, Description, FieldError } from "@heroui/react";

export function Terms() {
  return (
    <Checkbox name="terms" defaultSelected>
      <Checkbox.Content>
        <Checkbox.Control>
          <Checkbox.Indicator />
        </Checkbox.Control>
        Принимаю условия
      </Checkbox.Content>
      <Description>Необходимо для регистрации</Description>
      <FieldError>Подтвердите согласие</FieldError>
    </Checkbox>
  );
}
```

Пропсы: `isSelected`, `defaultSelected`, `isIndeterminate`, `isDisabled`, `isInvalid`, `isReadOnly`, `isRequired`, `validate`, `validationBehavior` (`'native' | 'aria'`), `variant` (`"primary" | "secondary"`), `name`, `value`, `onChange: (isSelected: boolean) => void`.

**Анатомия (важно!):** `Checkbox` → `Checkbox.Content` (кликабельный `<label>`) → `Checkbox.Control` → `Checkbox.Indicator`. Текст-лейбл — **плейн-текст внутри `Checkbox.Content`**. `Description`/`FieldError` — **сиблинги** `Checkbox.Content`.
Без текста — обязателен `aria-label` на `Checkbox`.

#### CheckboxGroup

```tsx
import { Checkbox, CheckboxGroup, Description, Label } from "@heroui/react";

export function Interests() {
  return (
    <CheckboxGroup name="interests" defaultValue={["coding"]}>
      <Label>Интересы</Label>
      <Description>Выберите всё подходящее</Description>
      <Checkbox value="coding">
        <Checkbox.Content>
          <Checkbox.Control><Checkbox.Indicator /></Checkbox.Control>
          Код
        </Checkbox.Content>
      </Checkbox>
    </CheckboxGroup>
  );
}
```

`value`/`defaultValue`: `string[]`; `onChange: (value: string[]) => void`; `name`, `isDisabled`, `isRequired`, `isReadOnly`, `isInvalid`.

#### RadioGroup + Radio

```tsx
import { Description, Label, Radio, RadioGroup } from "@heroui/react";

export function Plan() {
  return (
    <RadioGroup defaultValue="premium" name="plan">
      <Label>Тариф</Label>
      <Description>Выберите подходящий</Description>
      <Radio value="basic">
        <Radio.Content>
          <Radio.Control><Radio.Indicator /></Radio.Control>
          Basic
        </Radio.Content>
        <Description>100 сообщений в месяц</Description>
      </Radio>
      <Radio value="premium">
        <Radio.Content>
          <Radio.Control><Radio.Indicator /></Radio.Control>
          Premium
        </Radio.Content>
      </Radio>
    </RadioGroup>
  );
}
```

**RadioGroup:** `value`/`defaultValue` (string), `onChange: (value: string) => void`, `orientation: 'horizontal' | 'vertical'` (по умолчанию `'vertical'`), `variant` (`"primary" | "secondary"`), `isDisabled`, `isRequired`, `isReadOnly`, `isInvalid`, `name`.
**Radio:** `value`, `isDisabled`, `name`; части `Radio.Content` → `Radio.Control` → `Radio.Indicator` (внутрь `Indicator` можно положить свою иконку).

#### Switch (+ SwitchGroup)

```tsx
import { Description, Label, Switch } from "@heroui/react";

export function Notifications() {
  return (
    <Switch defaultSelected name="notifications">
      <Switch.Control>
        <Switch.Thumb />
      </Switch.Control>
      <Switch.Content>
        <Label>Уведомления</Label>
        <Description>Письма о новых ответах</Description>
      </Switch.Content>
    </Switch>
  );
}
```

`size`: `'sm' | 'md' | 'lg'` (по умолчанию `'md'`); `isSelected`/`defaultSelected`; `onChange: (isSelected: boolean) => void`; `onPress`; `isDisabled`, `isInvalid`, `isReadOnly`, `isRequired`, `validate`, `validationBehavior`, `name`, `value`.
`SwitchGroup` (`orientation: 'horizontal' | 'vertical'`, по умолчанию `'vertical'`) — для нескольких переключателей, но чаще хватает `flex`.

#### Slider

```tsx
import { Label, Slider } from "@heroui/react";

export function Volume() {
  return (
    <Slider className="w-full max-w-xs" defaultValue={30}>
      <Label>Громкость</Label>
      <Slider.Output />
      <Slider.Track>
        <Slider.Fill />
        <Slider.Thumb />
      </Slider.Track>
    </Slider>
  );
}
```

`value`/`defaultValue`: `number | number[]`; `onChange`, `onChangeEnd`; `minValue` (0), `maxValue` (100), `step` (1); `formatOptions`; `orientation: "horizontal" | "vertical"`; `isDisabled`.
Части: `Slider.Output`, `Slider.Track`, `Slider.Fill`, `Slider.Steps` (точки), `Slider.Thumb` (`index` для мульти-thumb), `Slider.Marks` + `Slider.Mark value={n}`.

---

### 3.6 Tabs, Accordion, Disclosure, Breadcrumbs, Link, Pagination

#### Tabs

```tsx
import { Tabs } from "@heroui/react";

export function Sections() {
  return (
    <Tabs className="w-full max-w-md" defaultSelectedKey="overview">
      <Tabs.ListContainer>
        <Tabs.List aria-label="Разделы">
          <Tabs.Tab id="overview">
            Обзор
            <Tabs.Indicator />
          </Tabs.Tab>
          <Tabs.Tab id="analytics">
            Аналитика
            <Tabs.Indicator />
          </Tabs.Tab>
        </Tabs.List>
      </Tabs.ListContainer>
      <Tabs.Panel className="pt-4" id="overview">
        Контент обзора
      </Tabs.Panel>
      <Tabs.Panel className="pt-4" id="analytics">
        Контент аналитики
      </Tabs.Panel>
    </Tabs>
  );
}
```

**Пропсы `Tabs`:** `variant: "primary" | "secondary"` (по умолчанию `"primary"`; primary — заливка-индикатор, secondary — подчёркивание), `orientation: "horizontal" | "vertical"` (по умолчанию horizontal), `align: "start" | "center" | "end"` (по умолчанию `"center"`), `selectedKey`, `defaultSelectedKey`, `onSelectionChange: (key: Key) => void`.
⚠️ **Пропа `size` у Tabs в v3 нет.**
Части: `Tabs.ListContainer`, `Tabs.List` (нужен `aria-label`), `Tabs.Tab` (`id`, `isDisabled`), `Tabs.Indicator` (кладётся **внутрь каждого** `Tabs.Tab`), `Tabs.Separator` (опционально), `Tabs.Panel` (`id` = `id` таба).

#### Accordion

```tsx
import { Accordion } from "@heroui/react";
import { ChevronDown } from "lucide-react";

const items = [
  { id: "1", title: "Как оформить заказ?", content: "Выберите товар и оформите заказ." },
  { id: "2", title: "Как вернуть товар?", content: "В течение 30 дней." },
];

export function Faq() {
  return (
    <Accordion className="w-full max-w-md" allowsMultipleExpanded>
      {items.map((item) => (
        <Accordion.Item key={item.id} id={item.id}>
          <Accordion.Heading>
            <Accordion.Trigger>
              {item.title}
              <Accordion.Indicator>
                <ChevronDown className="size-4" />
              </Accordion.Indicator>
            </Accordion.Trigger>
          </Accordion.Heading>
          <Accordion.Panel>
            <Accordion.Body>{item.content}</Accordion.Body>
          </Accordion.Panel>
        </Accordion.Item>
      ))}
    </Accordion>
  );
}
```

`allowsMultipleExpanded` (по умолчанию `false`), `expandedKeys`/`defaultExpandedKeys`, `onExpandedChange: (keys: Set<Key>) => void`, `isDisabled`, `variant: "default" | "surface"` (по умолчанию `"default"`), `hideSeparator`.
Части: `Accordion.Item` (`id`, `isExpanded`, `defaultExpanded`, `onExpandedChange`, `isDisabled`), `Accordion.Heading`, `Accordion.Trigger` (внутрь — `Accordion.Indicator`), `Accordion.Panel`, `Accordion.Body`.

#### Disclosure / DisclosureGroup

Для одиночного «аккордеона» с заголовком. `Disclosure` + `Disclosure.Trigger` + `Disclosure.Content`; `DisclosureGroup` координирует несколько. Если нужен FAQ — проще `Accordion`.

#### Breadcrumbs

```tsx
import { Breadcrumbs } from "@heroui/react";

export function Crumbs() {
  return (
    <Breadcrumbs>
      <Breadcrumbs.Item href="/">Главная</Breadcrumbs.Item>
      <Breadcrumbs.Item href="/products">Товары</Breadcrumbs.Item>
      <Breadcrumbs.Item>Ноутбук</Breadcrumbs.Item>
    </Breadcrumbs>
  );
}
```

`separator` (по умолчанию chevron-right), `isDisabled`. Последний элемент **без `href`** автоматически становится `aria-current="page"`.

#### Link

```tsx
import { Link } from "@heroui/react";

export function External() {
  return (
    <Link href="https://heroui.com" rel="noopener noreferrer" target="_blank">
      Документация
      <Link.Icon aria-hidden="true" />
    </Link>
  );
}
```

`href`, `target` (по умолчанию `"_self"`), `rel`, `download`, `isDisabled`, `onPress`, `autoFocus`, `render`.
С `next/link` — либо `linkVariants()` из `@heroui/styles`, либо прямо класс `.link`:

```tsx
import NextLink from "next/link";
import { Link } from "@heroui/react";

export function NextLinkStyled() {
  return (
    <NextLink className="link hover:underline underline-offset-2" href="/about">
      О нас
      <Link.Icon className="link__icon" />
    </NextLink>
  );
}
```

#### Pagination

```tsx
"use client";

import { Pagination } from "@heroui/react";
import { useState } from "react";

export function Pager() {
  const [page, setPage] = useState(1);

  return (
    <Pagination className="justify-center" size="md">
      <Pagination.Content>
        <Pagination.Item>
          <Pagination.Previous isDisabled={page === 1} onPress={() => setPage((p) => p - 1)}>
            <Pagination.PreviousIcon />
            <span>Назад</span>
          </Pagination.Previous>
        </Pagination.Item>
        <Pagination.Item>
          <Pagination.Link isActive={page === 1} onPress={() => setPage(1)}>
            1
          </Pagination.Link>
        </Pagination.Item>
        <Pagination.Item>
          <Pagination.Ellipsis />
        </Pagination.Item>
        <Pagination.Item>
          <Pagination.Next isDisabled={page === 3} onPress={() => setPage((p) => p + 1)}>
            <span>Вперёд</span>
            <Pagination.NextIcon />
          </Pagination.Next>
        </Pagination.Item>
      </Pagination.Content>
    </Pagination>
  );
}
```

`size: "sm" | "md" | "lg"`. Кнопки используют `onPress`, не `onClick`. Есть также `Pagination.Summary`.

---

### 3.7 Оверлеи: Modal, AlertDialog, Drawer, Sheet, Popover, Tooltip

#### Modal

```tsx
"use client";

import { Button, Modal } from "@heroui/react";

export function ConfirmModal() {
  return (
    <Modal>
      <Button variant="secondary">Открыть</Button>
      <Modal.Backdrop>
        <Modal.Container>
          <Modal.Dialog className="sm:max-w-[420px]">
            <Modal.CloseTrigger />
            <Modal.Header>
              <Modal.Heading>Заголовок</Modal.Heading>
            </Modal.Header>
            <Modal.Body>
              <p>Текст модального окна.</p>
            </Modal.Body>
            <Modal.Footer>
              <Button slot="close" variant="tertiary">
                Отмена
              </Button>
              <Button slot="close">Готово</Button>
            </Modal.Footer>
          </Modal.Dialog>
        </Modal.Container>
      </Modal.Backdrop>
    </Modal>
  );
}
```

**Части:** `Modal.Trigger`, `Modal.Backdrop`, `Modal.Container`, `Modal.Dialog`, `Modal.Header`, `Modal.Icon`, `Modal.Heading`, `Modal.Body`, `Modal.Footer`, `Modal.CloseTrigger`.

| Часть | Ключевые пропсы |
|---|---|
| `Modal.Backdrop` | `variant: "opaque" \| "blur" \| "transparent"` (по умолчанию `"opaque"`), `isDismissable` (`true`), `isKeyboardDismissDisabled` (`false`), `isOpen`, `onOpenChange`, `UNSTABLE_portalContainer` |
| `Modal.Container` | `placement: "auto" \| "center" \| "top" \| "bottom"` (по умолчанию `"auto"`), `scroll: "inside" \| "outside"` (по умолчанию `"inside"`), `size: "xs" \| "sm" \| "md" \| "lg" \| "cover" \| "full"` (по умолчанию `"md"`) |
| `Modal.Dialog` | `role` (`"dialog"`), `aria-label`, `aria-labelledby`, `aria-describedby`, `children` может быть функцией `({close}) => ...` |
| `Modal` (корень) | `children`, `state` (`UseOverlayStateReturn`) |

**Программное управление** — `useOverlayState`:

```tsx
"use client";

import { Button, Modal, useOverlayState } from "@heroui/react";

export function ControlledModal() {
  const state = useOverlayState({ defaultOpen: false, onOpenChange: (o) => console.log(o) });

  return (
    <>
      <Button onPress={state.open}>Открыть</Button>
      <Modal state={state}>
        <Modal.Backdrop>
          <Modal.Container>
            <Modal.Dialog>
              <Modal.Header><Modal.Heading>Привет</Modal.Heading></Modal.Header>
              <Modal.Body>Контент</Modal.Body>
            </Modal.Dialog>
          </Modal.Container>
        </Modal.Backdrop>
      </Modal>
    </>
  );
}
```

`state`: `isOpen`, `open()`, `close()`, `toggle()`, `setOpen()`.

**Особенности:**
- Кнопка внутри модалки закрывает её через `slot="close"` — не нужен `onPress={state.close}`.
- `Modal.Dialog` всегда внутри `Modal.Container`, тот — внутри `Modal.Backdrop`.
- `Dialog` — **не отдельный компонент**, только `Modal.Dialog` / `AlertDialog.Dialog`.

#### AlertDialog (подтверждение действия)

```tsx
"use client";

import { AlertDialog, Button } from "@heroui/react";

export function DeleteConfirm() {
  return (
    <AlertDialog>
      <Button variant="danger">Удалить проект</Button>
      <AlertDialog.Backdrop>
        <AlertDialog.Container>
          <AlertDialog.Dialog className="sm:max-w-[400px]">
            <AlertDialog.CloseTrigger />
            <AlertDialog.Header>
              <AlertDialog.Icon status="danger" />
              <AlertDialog.Heading>Удалить проект навсегда?</AlertDialog.Heading>
            </AlertDialog.Header>
            <AlertDialog.Body>Действие нельзя отменить.</AlertDialog.Body>
            <AlertDialog.Footer>
              <Button slot="close" variant="tertiary">Отмена</Button>
              <Button slot="close" variant="danger">Удалить</Button>
            </AlertDialog.Footer>
          </AlertDialog.Dialog>
        </AlertDialog.Container>
      </AlertDialog.Backdrop>
    </AlertDialog>
  );
}
```

Отличия от `Modal`: `isDismissable` по умолчанию **`false`**, `isKeyboardDismissDisabled` по умолчанию **`true`** (нельзя закрыть кликом по фону и Esc), `role="alertdialog"`, `AlertDialog.Icon` с `status: "default" | "accent" | "success" | "warning" | "danger"` (по умолчанию `"danger"`). Размеры `Container`: `xs|sm|md|lg|cover`.

#### Drawer

```tsx
"use client";

import { Button, Drawer } from "@heroui/react";

export function SettingsDrawer() {
  return (
    <Drawer>
      <Button variant="secondary">Открыть панель</Button>
      <Drawer.Backdrop>
        <Drawer.Content placement="right">
          <Drawer.Dialog>
            <Drawer.Handle />
            <Drawer.CloseTrigger />
            <Drawer.Header>
              <Drawer.Heading>Настройки</Drawer.Heading>
            </Drawer.Header>
            <Drawer.Body>Содержимое</Drawer.Body>
            <Drawer.Footer>
              <Button slot="close" variant="secondary">Отмена</Button>
              <Button slot="close">Сохранить</Button>
            </Drawer.Footer>
          </Drawer.Dialog>
        </Drawer.Content>
      </Drawer.Backdrop>
    </Drawer>
  );
}
```

`Drawer.Content`: `placement: "top" | "bottom" | "left" | "right"` (по умолчанию `"bottom"`).
`Drawer.Backdrop`: `variant: "opaque" | "blur" | "transparent"`, `isDismissable` (`true`), `isKeyboardDismissDisabled` (`false`), `isOpen`, `onOpenChange`.
Корень `Drawer`: `state` (из `useOverlayState`). Части: `Trigger`, `Backdrop`, `Content`, `Dialog`, `Header`, `Heading`, `Body`, `Footer`, `Handle`, `CloseTrigger`.
Свайп-закрытие по `Handle` встроено.

#### Sheet (новый свайпаемый оверлей, Drawer не заменяет)

```tsx
"use client";

import { Button, Sheet } from "@heroui/react";

export function BottomSheet() {
  return (
    <Sheet>
      <Sheet.Trigger>
        <Button variant="secondary">Открыть шторку</Button>
      </Sheet.Trigger>
      <Sheet.Backdrop>
        <Sheet.Content className="mx-auto max-h-[95vh] max-w-[420px]">
          <Sheet.Dialog>
            <Sheet.Handle />
            <Sheet.CloseTrigger />
            <Sheet.Header>
              <Sheet.Heading>Заголовок</Sheet.Heading>
            </Sheet.Header>
            <Sheet.Body>Контент</Sheet.Body>
            <Sheet.Footer>
              <Sheet.Close>
                <Button variant="secondary">Закрыть</Button>
              </Sheet.Close>
            </Sheet.Footer>
          </Sheet.Dialog>
        </Sheet.Content>
      </Sheet.Backdrop>
    </Sheet>
  );
}
```

Корень: `isOpen`, `defaultOpen`, `onOpenChange`, `onClose`, `onAnimationEnd`, `placement` (`bottom|top|left|right`), `isDismissable` (`true`), `isDetached`, `snapPoints` (`(number | string)[]`). Есть `Sheet.NestedRoot` для вложенных шторок, `Sheet.Close`, `Sheet.CloseTrigger`, `Sheet.Root` = `Sheet`.

#### Popover

```tsx
import { Button, Popover } from "@heroui/react";

export function PopoverExample() {
  return (
    <Popover>
      <Button>Открыть</Button>
      <Popover.Content className="max-w-64" placement="bottom">
        <Popover.Arrow />
        <Popover.Dialog>
          <Popover.Heading>Заголовок</Popover.Heading>
          <p className="mt-2 text-sm text-muted">Произвольный контент.</p>
        </Popover.Dialog>
      </Popover.Content>
    </Popover>
  );
}
```

Корень: `isOpen`, `defaultOpen`, `onOpenChange`.
`Popover.Content`: `placement` (`"top" | "bottom" | "left" | "right"` и вариации), `offset` (8), `shouldFlip` (`true`).
Части: `Popover.Trigger`, `Popover.Content`, `Popover.Arrow`, `Popover.Dialog`, `Popover.Heading`.

#### Tooltip

```tsx
import { Button, Tooltip } from "@heroui/react";

export function Hint() {
  return (
    <Tooltip delay={0}>
      <Button variant="secondary">Наведи</Button>
      <Tooltip.Content>
        <p>Подсказка</p>
      </Tooltip.Content>
    </Tooltip>
  );
}
```

Корень: `delay` (1500 или `--tooltip-delay`), `closeDelay` (500 или `--tooltip-close-delay`), `trigger` (`"hover" | "focus"`, по умолчанию `"hover"`), `isDisabled`, `shouldSkipAnimation`.
`Tooltip.Content`: `showArrow` (`false`), `offset` (3, с arrow — 7), `placement` (по умолчанию `"top"`).
Части: `Tooltip.Trigger`, `Tooltip.Content`, `Tooltip.Arrow`.

---

### 3.8 Toast (ToastProvider) и Alert

#### Toast

В v3 тосты — это **глобальный `toast()` + `<Toast.Provider />`** в корне приложения. Провайдер один на приложение.

`app/layout.tsx`:

```tsx
import { Toast } from "@heroui/react";
import "./globals.css";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" suppressHydrationWarning>
      <body className="bg-background text-foreground">
        {children}
        <Toast.Provider placement="bottom end" />
      </body>
    </html>
  );
}
```

Вызов из любого клиентского кода:

```tsx
"use client";

import { Button, toast } from "@heroui/react";

export function ToastDemo() {
  return (
    <Button
      onPress={() => {
        toast.success("Файл сохранён", { description: "Черновик обновлён" });
      }}
    >
      Сохранить
    </Button>
  );
}
```

**Методы `toast`:** `toast(msg, options)`, `toast.success`, `toast.info`, `toast.warning`, `toast.danger`, `toast.update(id, msg, options)`, `toast.promise(promise, {loading, success, error})`, `toast.close(key)`, `toast.clear()`, `toast.pauseAll()`, `toast.resumeAll()`.

**Опции:** `title` (для `toast.success` — первый аргумент), `description`, `variant: "default" | "accent" | "success" | "warning" | "danger"` (по умолчанию `"default"`), `indicator`, `actionProps` (пропсы кнопки-действия), `isLoading`, `timeout` (**4000 мс**, `0` — не закрывать), `onClose`.

**`Toast.Provider`:** `placement: "top start" | "top" | "top end" | "bottom start" | "bottom" | "bottom end"` (по умолчанию `"bottom"`), `gap` (12), `maxVisibleToasts` (3), `hotkey` (`["altKey", "KeyT"]`), `scaleFactor` (0.05), `width` (460), `isExpanded`, `queue`.
**Анатомия кастомного тоста:** `Toast` → `Toast.Indicator`, `Toast.Content` (`Toast.Title`, `Toast.Description`), `Toast.ActionButton`, `Toast.CloseButton`.
**`ToastQueue`:** для нескольких очередей/мест (`<Toast.Provider queue={myQueue} />`); методы `add`, `update`, `close`, `pauseAll`, `resumeAll`, `clear`, `subscribe`.

#### Alert

```tsx
import { Alert, Button } from "@heroui/react";

export function Banner() {
  return (
    <Alert status="warning">
      <Alert.Indicator />
      <Alert.Content>
        <Alert.Title>Не удалось подключиться</Alert.Title>
        <Alert.Description>Проверьте соединение и повторите попытку.</Alert.Description>
      </Alert.Content>
      <Button size="sm" variant="primary">
        Повторить
      </Button>
    </Alert>
  );
}
```

`status: "default" | "accent" | "success" | "warning" | "danger"` (по умолчанию `"default"`).
Части: `Alert.Indicator`, `Alert.Content`, `Alert.Title`, `Alert.Description`.

---

### 3.9 Отображение данных: Card, Chip, Badge, Avatar

#### Card

```tsx
import { Card } from "@heroui/react";

export function ProjectCard() {
  return (
    <Card className="w-[400px]">
      <Card.Header>
        <Card.Title>Название проекта</Card.Title>
        <Card.Description>Короткое описание в одну-две строки.</Card.Description>
      </Card.Header>
      <Card.Content>Основной контент</Card.Content>
      <Card.Footer>Действия</Card.Footer>
    </Card>
  );
}
```

`variant: "transparent" | "default" | "secondary" | "tertiary"` (по умолчанию `"default"`).
Части: `Card.Header`, `Card.Title` (рендерится как `h3`), `Card.Description` (`p`), `Card.Content`, `Card.Footer`.
`Card.Title`/`Description` можно рендерить в другие теги через `render`.

#### Chip

```tsx
import { Chip } from "@heroui/react";

export function Labels() {
  return (
    <div className="flex flex-wrap gap-3">
      <Chip>Default</Chip>
      <Chip color="accent" variant="soft" size="sm">Accent</Chip>
      <Chip color="success">Готово</Chip>
      <Chip color="warning">Внимание</Chip>
      <Chip color="danger">Ошибка</Chip>
    </div>
  );
}
```

`color`: `"default" | "accent" | "success" | "warning" | "danger"` (по умолчанию `"default"`).
`variant`: `"primary" | "secondary" | "tertiary" | "soft"` (по умолчанию `"secondary"`).
`size`: `"sm" | "md" | "lg"` (по умолчанию `"md"`).
Плейн-текст автоматически оборачивается в `<Chip.Label>`.

#### Badge

```tsx
import { Avatar, Badge } from "@heroui/react";

export function NotificationDot() {
  return (
    <Badge.Anchor>
      <Avatar>
        <Avatar.Fallback>JD</Avatar.Fallback>
      </Avatar>
      <Badge color="danger" size="sm">5</Badge>
    </Badge.Anchor>
  );
}
```

`color` как у Chip; `variant: "primary" | "secondary" | "soft"` (по умолчанию `"primary"`); `size: "sm" | "md" | "lg"`; `placement: "top-right" | "top-left" | "bottom-right" | "bottom-left"` (по умолчанию `"top-right"`).
Без `children` — рендерится точкой. Для самостоятельного «ярлыка» используй `Chip`, не `Badge`.

#### Avatar / AvatarGroup

```tsx
import { Avatar } from "@heroui/react";

export function User() {
  return (
    <Avatar size="md" color="accent">
      <Avatar.Image alt="Иван" src="/avatar.jpg" />
      <Avatar.Fallback>ИВ</Avatar.Fallback>
    </Avatar>
  );
}
```

`size: 'sm' | 'md' | 'lg'` (по умолчанию `'md'`); `color` (`default|accent|success|warning|danger`); `variant: 'default' | 'soft'`.
`Avatar.Image`: `src`, `srcSet`, `sizes`, `alt`, `asChild` (для `next/image`), `onLoad`, `onError`, `crossOrigin`, `loading`.
`Avatar.Fallback`: `delayMs`, `color`.

`AvatarGroup`: `size`/`color`/`variant` (наследуются детьми), `max`, `isGrid`, `overlap: 'clip' | 'ring'`, `AvatarGroup.Count`.
⚠️ В v2 был проп `total` — в v3 вместо него явный `<AvatarGroup.Count>+3</AvatarGroup.Count>`.

---

### 3.10 Утилитарные: Separator, Skeleton, ScrollShadow, Spinner, ProgressBar, ProgressCircle, Meter, Surface, Toolbar, Typography, Kbd, Tag

#### Separator

```tsx
import { Separator } from "@heroui/react";

export function Divider() {
  return <Separator className="my-4" orientation="horizontal" variant="default" />;
}
```

`orientation: 'horizontal' | 'vertical'` (по умолчанию horizontal); `variant: 'default' | 'secondary' | 'tertiary'`; `isDecorative`.

#### Skeleton

```tsx
import { Skeleton } from "@heroui/react";

export function LoadingCard() {
  return (
    <div className="w-[250px] space-y-3">
      <Skeleton className="h-32 rounded-lg" />
      <Skeleton className="h-3 w-3/5 rounded-lg" />
      <Skeleton className="h-3 w-4/5 rounded-lg" />
    </div>
  );
}
```

`animationType: "shimmer" | "pulse" | "none"` — по умолчанию берётся из `--skeleton-animation` (в теме `shimmer`).

#### ScrollShadow

```tsx
import { ScrollShadow } from "@heroui/react";

export function Scrollable() {
  return (
    <ScrollShadow className="max-h-[240px] p-4" orientation="vertical" size={40}>
      <div className="space-y-4">{/* длинный контент */}</div>
    </ScrollShadow>
  );
}
```

`orientation: "vertical" | "horizontal"`; `variant: "fade"`; `size` (40 — размер градиента в px); `offset` (0); `hideScrollBar` (`false`); `isEnabled` (`true`); `visibility: "auto" | "both" | "top" | "bottom" | "left" | "right" | "none"`; `onVisibilityChange`.

#### Spinner

```tsx
import { Spinner } from "@heroui/react";

export function Loading() {
  return <Spinner size="md" color="accent" />;
}
```

`size: "sm" | "md" | "lg" | "xl"` (по умолчанию `"md"`); `color: "current" | "accent" | "success" | "warning" | "danger"` (по умолчанию `"accent"`; `current` — наследует `currentColor`, удобно внутри кнопки).

#### ProgressBar / ProgressCircle / Meter

```tsx
import { Label, ProgressBar, ProgressCircle } from "@heroui/react";

export function Progress() {
  return (
    <div className="flex flex-col gap-4">
      <ProgressBar aria-label="Загрузка" className="w-64" value={60}>
        <Label>Загрузка</Label>
        <ProgressBar.Output />
        <ProgressBar.Track>
          <ProgressBar.Fill />
        </ProgressBar.Track>
      </ProgressBar>

      <ProgressCircle aria-label="Загрузка" value={60}>
        <ProgressCircle.Track>
          <ProgressCircle.TrackCircle />
          <ProgressCircle.FillCircle />
        </ProgressCircle.Track>
      </ProgressCircle>
    </div>
  );
}
```

Общие пропсы: `value` (0), `minValue` (0), `maxValue` (100), `isIndeterminate` (`false`), `size: "sm" | "md" | "lg"`, `color: "default" | "accent" | "success" | "warning" | "danger"` (по умолчанию `"accent"`), `formatOptions` (по умолчанию `{style: 'percent'}`), `valueLabel`.
`ProgressBar` дополнительно: `ProgressBar.Output`, `ProgressBar.Track`, `ProgressBar.Fill`.
`ProgressCircle`: `Track` → `TrackCircle` + `FillCircle`.
`Meter` — та же анатомия, что у `ProgressBar`, но **без** `isIndeterminate` (это «значение в диапазоне», а не «прогресс»): `Label`, `Meter.Output`, `Meter.Track`, `Meter.Fill`.

#### Surface

```tsx
import { Surface } from "@heroui/react";

export function Panel() {
  return (
    <Surface className="flex flex-col gap-3 rounded-3xl p-6" variant="secondary">
      <h3 className="text-base font-semibold text-foreground">Заголовок</h3>
      <p className="text-sm text-muted">Текст на поверхности.</p>
    </Surface>
  );
}
```

`variant: "transparent" | "default" | "secondary" | "tertiary"` (по умолчанию `"default"`). Внутри задаёт `SurfaceContext` — дочерние компоненты подхватывают вариант.

#### Toolbar

```tsx
import { Button, ButtonGroup, Toolbar } from "@heroui/react";

export function Editor() {
  return (
    <Toolbar aria-label="Форматирование" isAttached>
      <ButtonGroup variant="tertiary">
        <Button isIconOnly aria-label="Копировать">К</Button>
        <Button isIconOnly aria-label="Вставить">
          <ButtonGroup.Separator />В
        </Button>
      </ButtonGroup>
    </Toolbar>
  );
}
```

`isAttached` (`false` — фон surface с полным скруглением), `orientation: "horizontal" | "vertical"`, `aria-label`/`aria-labelledby`. Внутри — `ButtonGroup`/`ToggleButtonGroup`/`Separator`, клавиатурная навигация стрелками.

#### Typography

```tsx
import { Typography } from "@heroui/react";

export function Text() {
  return (
    <>
      <Typography type="h2">Заголовок</Typography>
      <Typography type="body-sm" color="muted" truncate>
        Мелкий приглушённый текст
      </Typography>
    </>
  );
}
```

`type: 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'h6' | 'body' | 'body-sm' | 'body-xs' | 'code'` (по умолчанию `'body'`); `align: 'start' | 'center' | 'end' | 'justify'`; `color: 'default' | 'muted'`; `weight: 'normal' | 'medium' | 'semibold' | 'bold'`; `truncate`.

#### Kbd

```tsx
import { Kbd } from "@heroui/react";

export function Shortcut() {
  return (
    <Kbd>
      <Kbd.Abbr keyValue="command" />
      <Kbd.Content>K</Kbd.Content>
    </Kbd>
  );
}
```

`variant: "default" | "light"`. `Kbd.Abbr` принимает `keyValue`: `command`, `shift`, `ctrl`, `option`, `alt`, `win`, `enter`, `delete`, `escape`, `tab`, `space`, `capslock`, `help`, `up`, `down`, `left`, `right`, `pageup`, `pagedown`, `home`, `end`, `fn`.

#### Tag / TagGroup

```tsx
"use client";

import { Tag, TagGroup } from "@heroui/react";

export function Tags() {
  return (
    <TagGroup aria-label="Метки" selectionMode="single">
      <TagGroup.List>
        <Tag id="news">Новости</Tag>
        <Tag id="travel">Путешествия</Tag>
      </TagGroup.List>
    </TagGroup>
  );
}
```

`TagGroup`: `selectionMode` (`"none" | "single" | "multiple"`, по умолчанию `"none"`), `selectedKeys`, `defaultSelectedKeys`, `onSelectionChange`, `disabledKeys`, `isDisabled`, `onRemove`, `size: "sm" | "md" | "lg"` (по умолчанию `"md"`), `variant: "default" | "surface"` (по умолчанию `"default"`).
`size`/`variant` **нельзя** задать на отдельном `Tag` — только на группе.
`Tag.RemoveButton` рендерится автоматически при заданном `onRemove`.

---

### 3.11 Table

```tsx
import { Table } from "@heroui/react";

export function TeamTable() {
  return (
    <Table>
      <Table.ScrollContainer>
        <Table.Content aria-label="Команда" className="min-w-[600px]">
          <Table.Header>
            <Table.Column isRowHeader>Имя</Table.Column>
            <Table.Column>Роль</Table.Column>
            <Table.Column>Статус</Table.Column>
          </Table.Header>
          <Table.Body>
            <Table.Row id="1">
              <Table.Cell>Kate Moore</Table.Cell>
              <Table.Cell>CEO</Table.Cell>
              <Table.Cell>Active</Table.Cell>
            </Table.Row>
            <Table.Row id="2">
              <Table.Cell>John Smith</Table.Cell>
              <Table.Cell>CTO</Table.Cell>
              <Table.Cell>Active</Table.Cell>
            </Table.Row>
          </Table.Body>
        </Table.Content>
      </Table.ScrollContainer>
      <Table.Footer>{/* опционально: пагинация */}</Table.Footer>
    </Table>
  );
}
```

**`Table`:** `variant: "primary" | "secondary"` (по умолчанию `"primary"`; primary — серая подложка-контейнер, secondary — плоская с прозрачными строками).
**`Table.Content`:** `aria-label`, `selectionMode: "none" | "single" | "multiple"`, `selectedKeys`, `onSelectionChange`, `sortDescriptor`, `onSortChange`.
**`Table.Header`:** `columns` + render-prop `children` для динамических колонок.
**`Table.Column`:** `id`, `allowsSorting`, `isRowHeader`, `defaultWidth`, `minWidth`, `children` может быть функцией `(values: ColumnRenderProps) => ...`.
**`Table.Body`:** `items`, `renderEmptyState`, render-prop `children`.
**`Table.Row`:** `id`, `className`. **`Table.Cell`:** `className`.
**Прочее:** `Table.SortableColumnHeader` (`sortDirection`, `showIndicator`, `indicator`), `Table.ColumnResizer`, `Table.ResizableContainer`, `Table.LoadMore` (`isLoading`, `onLoadMore`), `Table.LoadMoreContent`, `Table.Collection`, `Table.Footer`, `Table.ScrollContainer`.

**Сортировка (шаблон):**

```tsx
"use client";

import { Table } from "@heroui/react";
import { useState } from "react";

export function SortableTable() {
  const [sortDescriptor, setSortDescriptor] = useState({ column: "name", direction: "ascending" });

  return (
    <Table>
      <Table.ScrollContainer>
        <Table.Content
          aria-label="Сортировка"
          sortDescriptor={sortDescriptor}
          onSortChange={(d) => setSortDescriptor({ column: String(d.column), direction: d.direction })}
        >
          <Table.Header>
            <Table.Column allowsSorting id="name" isRowHeader>
              {({ sortDirection }) => (
                <Table.SortableColumnHeader sortDirection={sortDirection}>Имя</Table.SortableColumnHeader>
              )}
            </Table.Column>
          </Table.Header>
          <Table.Body items={[]}>
            {/* строки */}
          </Table.Body>
        </Table.Content>
      </Table.ScrollContainer>
    </Table>
  );
}
```

---

## 4. Полный список компонентов v3.2.9

Всё экспортируется из корня `@heroui/react` (87 каталогов в `dist/components`):

**Кнопки:** `Button`, `ButtonGroup`, `CloseButton`, `ToggleButton`, `ToggleButtonGroup`
**Коллекции:** `Dropdown`, `ListBox`, `ListBoxItem`, `ListBoxSection`, `Menu`, `MenuItem`, `MenuSection`, `TagGroup`, `Tag`
**Цвет:** `ColorArea`, `ColorField`, `ColorInputGroup`, `ColorPicker`, `ColorSlider`, `ColorSwatch`, `ColorSwatchPicker`
**Контролы:** `Slider`, `Switch`, `SwitchGroup`
**Данные:** `Badge`, `Chip`, `Table`
**Дата и время:** `Calendar`, `RangeCalendar`, `CalendarYearPicker`, `DateField`, `DatePicker`, `DateRangePicker`, `DateInputGroup`, `TimeField`
**Фeedback:** `Alert`, `Meter`, `ProgressBar`, `ProgressCircle`, `Skeleton`, `Spinner`, `EmptyState`
**Формы:** `Checkbox`, `CheckboxGroup`, `Description`, `ErrorMessage`, `FieldError`, `Fieldset`, `Form`, `Input`, `InputGroup`, `InputOTP`, `Label`, `NumberField`, `Radio`, `RadioGroup`, `SearchField`, `TextArea`, `TextField`
**Layout:** `Card`, `Separator`, `Surface`, `Header`, `Toolbar`, `ScrollShadow`
**Медиа:** `Avatar`, `AvatarGroup`
**Навигация:** `Accordion`, `Breadcrumbs`, `Disclosure`, `DisclosureGroup`, `Link`, `Pagination`, `Tabs`
**Оверлеи:** `AlertDialog`, `Drawer`, `Modal`, `Popover`, `Sheet`, `Toast`, `Tooltip`
**Пикеры:** `Autocomplete`, `ComboBox`, `Select`
**Типографика:** `Kbd`, `Typography`
**Утилиты:** `ScrollShadow`
**Прочее:** `icons` (встроенные иконки), `rac` (реэкспорт React Aria Components: `Collection`, `ListBoxLoadMoreItem`, `RouterProvider`, `I18nProvider`, `Pressable`, `Focusable`, `OverlayTriggerStateContext`, `DisclosureStateContext`)

**Хуки** (`import { ... } from "@heroui/react"`): `useTheme`, `useOverlayState`, `useMediaQuery`, `useMounted`, `useIsHydrated`, `useCssVariable`, `useListData`, `useMeasuredHeight`, `useSafeLayoutEffect`, `useIsomorphicLayoutEffect`.

**Плюс из `@heroui/styles`:** все `*Variants` (`buttonVariants`, `cardVariants`, `linkVariants`, …), `tv`, `cn`, типы `VariantProps`.

---

## 5. Тема: светлая/тёмная, токены, свои цвета

### 5.1 Переключение темы — это просто класс/атрибут на `<html>`

Theme-driven CSS читает переменные с корневого элемента, провайдер не нужен.

```html
<!-- светлая -->
<html class="light" data-theme="light">
  <body class="bg-background text-foreground">

<!-- тёмная -->
<html class="dark" data-theme="dark">
  <body class="bg-background text-foreground">
```

Правила:

- `@heroui/styles` слушает и `.dark`/`.light`, и `[data-theme="dark"]`/`[data-theme="light"]`.
- Если ставишь оба — **держи синхронными**, иначе получишь разные темы для разных частей UI.
- `bg-background text-foreground` на `<body>` — обязательный минимум, иначе фон страницы не переключится.
- Тему навешивай **на `<html>`**, не на вложенный div: оверлеи (`Modal`, `Popover`, `Tooltip`) рендерятся в портал вне корня приложения, а hover/soft-цвета вычисляются на корне.

### 5.2 Next.js: next-themes (рекомендуется) или встроенный `useTheme`

```tsx
// app/providers.tsx
"use client";

import { ThemeProvider as NextThemesProvider } from "next-themes";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <NextThemesProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      {children}
    </NextThemesProvider>
  );
}
```

```tsx
// app/layout.tsx
import "./globals.css";
import { Providers } from "./providers";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru" suppressHydrationWarning>
      <body className="bg-background text-foreground">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
```

`suppressHydrationWarning` обязателен — next-themes меняет класс до гидратации.

Переключатель:

```tsx
"use client";

import { Button } from "@heroui/react";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

export function ThemeSwitcher() {
  const [mounted, setMounted] = useState(false);
  const { resolvedTheme, setTheme } = useTheme();

  useEffect(() => setMounted(true), []);
  if (!mounted) return null;

  return (
    <Button
      variant="tertiary"
      aria-label="Переключить тему"
      onPress={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
    >
      {resolvedTheme === "dark" ? "Светлая" : "Тёмная"}
    </Button>
  );
}
```

Для не-Next окружений есть **свой хук** `useTheme` из `@heroui/react`:

```tsx
import { useTheme } from "@heroui/react";

const { theme, resolvedTheme, setTheme } = useTheme("system");
// theme: "system" | "light" | "dark" | имя кастомной темы
// resolvedTheme: конкретный класс, undefined во время SSR
// setTheme("dark")
```

⚠️ Один контроллер темы на приложение: либо `next-themes`, либо `useTheme` из HeroUI — не оба.

### 5.3 CSS-переменные (полный список из `@heroui/styles`)

Базовые (не меняются между темами): `--white`, `--black`, `--snow`, `--eclipse`, `--spacing`, `--border-width` (1px), `--field-border-width` (0px), `--disabled-opacity` (0.5), `--ring-offset-width` (2px), `--cursor-interactive`, `--cursor-disabled`, `--radius` (0.5rem), `--field-radius`, `--accent` (общий hue акцента), `--accent-foreground`, `--success`, `--success-foreground`, `--field-border` (transparent), `--skeleton-animation` (shimmer), `--tooltip-delay` (1500ms), `--tooltip-close-delay` (500ms).

Семантические (переопределяются в `.dark`):

| Переменная | Роль | Light |
|---|---|---|
| `--background` | фон страницы | `oklch(0.9702 0 0)` |
| `--foreground` | основной текст | `--eclipse` |
| `--surface` | карточки, аккордеоны, disclosure | `--white` |
| `--surface-foreground` | текст на surface | `--foreground` |
| `--surface-secondary` / `--surface-tertiary` | вложенные поверхности | — |
| `--surface-hover` | hover поверхностей | вычисляется |
| `--overlay` | тултипы/поповеры/модалки/меню | `--white` |
| `--overlay-foreground` | текст на overlay | `--foreground` |
| `--muted` | приглушённый текст | `oklch(0.5517 0.0138 285.94)` |
| `--default` / `--default-foreground` | нейтральная «кнопка по умолчанию» | `oklch(94% …)` |
| `--accent` / `--accent-foreground` | акцент | `oklch(0.6204 0.195 253.83)` |
| `--success` / `--success-foreground` | успех | `oklch(0.7329 0.1935 150.81)` |
| `--warning` / `--warning-foreground` | предупреждение | `oklch(0.7819 0.1585 72.33)` |
| `--danger` / `--danger-foreground` | ошибка | `oklch(0.6532 0.2328 25.74)` |
| `--border` | границы | `oklch(90% 0.004 286.32)` |
| `--separator` | разделители | `oklch(92% 0.004 286.32)` |
| `--focus` | фокус-ринг | `--accent` |
| `--link` | цвет ссылки | `--foreground` |
| `--backdrop` | подложка оверлеев | `rgba(0,0,0,.5)` |
| `--segment` / `--segment-foreground` | сегменты (tabs) | `--white` |
| `--field-background` / `--field-foreground` / `--field-placeholder` | поля ввода | `--white` / dark-текст / `--muted` |
| `--background-secondary` / `--background-tertiary` / `--background-inverse` | уровни фона | вычисляются |
| `--fill` / `--fill-hover` | полупрозрачная заливка для `secondary`-полей и трека Tabs | `color-mix(foreground 4.5%)` |
| `--{accent,success,warning,danger}-hover` | hover-состояния | вычисляются |
| `--{accent,success,warning,danger,default}-soft` + `-soft-foreground` + `-soft-hover` | «мягкие» заливки | вычисляются |
| `--separator-secondary` / `--separator-tertiary` | уровни разделителей | вычисляются |
| `--border-secondary` / `--border-tertiary` | уровни границ | вычисляются |
| `--surface-shadow` / `--overlay-shadow` / `--field-shadow` | тени | заданы в теме |
| `--scrollbar`, `--scrollbar-thumb`, `--scrollbar-track`, `--scrollbar-gutter`, `--scrollbar-width`, `--scrollbar-color` | скроллбары | — |

Модификаторы: `data-vibrant-palette="true"` — более насыщенные `*-soft-foreground`; `data-reduce-motion="true"` — принудительно уменьшить анимации.

### 5.4 Мост в Tailwind: какие утилиты доступны

`@heroui/styles` объявляет `@theme inline`, поэтому каждая `--color-*` даёт Tailwind-утилиты. Работает так:

| CSS-переменная | Tailwind-утилиты |
|---|---|
| `--background` | `bg-background` |
| `--foreground` | `text-foreground` |
| `--surface` / `--surface-foreground` | `bg-surface` / `text-surface-foreground` |
| `--surface-secondary` | `bg-surface-secondary` / `text-surface-secondary-foreground` |
| `--overlay` / `--overlay-foreground` | `bg-overlay` / `text-overlay-foreground` |
| `--muted` | `text-muted` |
| `--accent` | `bg-accent` / `text-accent` / `border-accent` |
| `--accent-foreground` | `text-accent-foreground` |
| `--accent-soft` / `--accent-soft-foreground` | `bg-accent-soft` / `text-accent-soft-foreground` |
| `--success` / `--warning` / `--danger` (+ `-foreground`, `-soft`, `-soft-foreground`) | `bg-success`, `text-danger-foreground`, `bg-warning-soft`, … |
| `--default` / `--default-foreground` | `bg-default` / `text-default-foreground` |
| `--border` / `--separator` | `border-border` / `border-separator` (+ `-secondary`, `-tertiary`) |
| `--fill` / `--fill-hover` | `bg-fill` / `bg-fill-hover` |
| `--focus` | `ring-focus` (в `focus-ring`), `border-focus` |
| `--link` | `text-link` |
| `--field`, `--field-hover`, `--field-foreground`, `--field-placeholder`, `--field-border`, `--field-focus` | `bg-field`, `text-field-foreground`, `placeholder:text-field-placeholder`, `border-field-border`, `focus:bg-field-focus` |
| `--surface-shadow` / `--overlay-shadow` / `--field-shadow` | `shadow-surface` / `shadow-overlay` / `shadow-field` |
| `--radius` | `rounded-xs…rounded-4xl` (пересчитываются от `--radius`) |
| `--radius-field` | `rounded-field` |
| `--ease-*` | `ease-smooth`, `ease-out-fluid`, `ease-in-out-cubic`, … |
| `--animate-*` | `animate-skeleton`, `animate-spin-fast`, `animate-caret-blink` |

Свои утилиты из `@heroui/styles` (`@utility`): `focus-ring`, `focus-field-ring`, `invalid-field-ring`, `status-focused`, `status-focused-field`, `status-invalid-field`, `status-disabled`, `status-pending`, `touch-target`, `no-highlight`, `scrollbar`, `scrollbar-thin`, `scrollbar-default`, `scrollbar-none`.

Кастомные варианты: `dark:` (учитывает `.dark`/`[data-theme="dark"]` **и** `prefers-color-scheme`), `motion-safe:`, `motion-reduce:`.

> ⚠️ `dark:` имеет fallback на системную тему. Если ОС тёмная, а вы поставили только `.light`, `dark:`-утилиты всё равно применятся. Поэтому ставьте `dark`/`light` осознанно и синхронно в `class` и `data-theme`, либо используйте токены (`bg-surface`) вместо `dark:`-костылей.

### 5.5 Свои цвета через `@theme` (Tailwind v4)

HeroUI-токены — обычные CSS-переменные, поэтому:

```css
/* app/globals.css */
@import "tailwindcss";
@import "@heroui/styles";

/* 1) Переопределяем встроенные токены – меняется весь UI */
:root {
  --accent: oklch(0.55 0.2 300);
  --radius: 0.375rem;
}

.dark,
[data-theme="dark"] {
  --accent: oklch(0.72 0.16 300);
}

/* 2) Добавляем СВОЙ семантический цвет в светлой и тёмной теме */
:root,
[data-theme="light"] {
  --info: oklch(0.6 0.15 210);
  --info-foreground: oklch(0.98 0 0);
}

.dark,
[data-theme="dark"] {
  --info: oklch(0.7 0.12 210);
  --info-foreground: oklch(0.15 0 0);
}

/* 3) Прокидываем его в Tailwind, чтобы появились bg-info / text-info-foreground */
@theme inline {
  --color-info: var(--info);
  --color-info-foreground: var(--info-foreground);
}
```

```tsx
<div className="bg-info text-info-foreground">Сообщение</div>
```

`@theme inline` нужен именно с `inline`, потому что значения — ссылки на другие CSS-переменные, которые меняются в `.dark`: Tailwind должен подставить `var(--info)`, а не «запечь» цвет.

### 5.6 Своя тема с именем (например `ocean`)

```css
/* src/themes/ocean.css */
@layer base {
  [data-theme="ocean"] {
    color-scheme: light;
    --background: oklch(0.985 0.015 225);
    --foreground: var(--eclipse);
    --surface: var(--white);
    --accent: oklch(0.45 0.15 230);
    --accent-foreground: var(--snow);
    --border: oklch(0.50 0.06 230 / 22%);
    --radius: 0.75rem;
  }

  [data-theme="ocean-dark"] {
    color-scheme: dark;
    --background: oklch(0.14 0.02 230);
    --foreground: var(--snow);
    --surface: oklch(0.2103 0.0059 285.89);
    --accent: oklch(0.86 0.08 230);
    --accent-foreground: var(--eclipse);
  }
}
```

```css
/* app/globals.css */
@import "tailwindcss";
@import "@heroui/styles";
@import "../src/themes/ocean.css" layer(theme);
```

```html
<html data-theme="ocean">        <!-- светлая ocean -->
<html data-theme="ocean-dark">   <!-- тёмная ocean -->
```

В `next-themes` для кастомных имён: `attribute="data-theme"` и `themes={["light", "dark", "ocean", "ocean-dark"]}`.

---

## 6. Как стилизовать и чего НЕ делать

### 6.1 Уровни вмешательства (от простого к сложному)

1. **`className` с Tailwind** — точечно, на одном экземпляре. Классы мёржатся с базовыми.
2. **Render props** — динамические классы по состоянию:

   ```tsx
   <Button className={({ isPressed }) => (isPressed ? "bg-accent-hover" : "")}>Нажми</Button>
   ```

3. **BEM-классы в `@layer components`** — глобально на весь компонент.
4. **CSS-переменные компонента** — например `--button-bg`, если нужно перекрасить только кнопки.
5. **`tv({ extend: ... })`** — свой компонент-обёртка с новыми вариантами.

### 6.2 BEM-классы

Схема: блок `.button`, элемент `.card__header`, модификатор `.button--primary`, `.button--lg`, `.button--icon-only`.

```css
@layer components {
  .button {
    @apply font-semibold uppercase;
  }

  .button--primary {
    @apply bg-indigo-600 text-white hover:bg-indigo-700;
  }

  /* свой модификатор */
  .button--brand {
    @apply bg-linear-to-r from-fuchsia-500 to-violet-600 text-white;
  }
}
```

Точные классы каждого компонента — в `docs/components/<name>.md` → раздел «CSS Classes» и в `@heroui/styles/dist/components/<name>.css`.

### 6.3 Data-атрибуты (состояния)

Все интерактивные компоненты выставляют `data-*`, как псевдоклассы:

| Состояние | Атрибут / псевдокласс |
|---|---|
| hover | `[data-hovered="true"]` / `:hover` |
| нажатие | `[data-pressed="true"]` / `:active` |
| фокус с клавиатуры | `[data-focus-visible="true"]` / `:focus-visible` |
| disabled | `[aria-disabled="true"]` / `:disabled` |
| pending | `[data-pending]` |
| выбрано | `[data-selected="true"]` |
| открыто | `[data-open="true"]` |
| invalid | `[data-invalid="true"]` |

```css
@layer components {
  .button[data-hovered="true"] { background: var(--accent-hover); }
  .button[data-pressed="true"] { transform: scale(0.97); }
  .button[data-focus-visible="true"] { outline: 2px solid var(--focus); }
}
```

### 6.4 Свои варианты через tailwind-variants

```tsx
import type { ButtonProps } from "@heroui/react";
import type { VariantProps } from "tailwind-variants";

import { Button, buttonVariants, tv } from "@heroui/react";

const brandButton = tv({
  base: "font-semibold tracking-wide uppercase",
  extend: buttonVariants,
  defaultVariants: { size: "md", variant: "primary" },
  variants: {
    variant: {
      brand: "text-white bg-linear-to-r from-fuchsia-500 to-violet-600",
    },
  },
});

type BrandVariants = VariantProps<typeof brandButton>;
type BrandButtonProps = Omit<ButtonProps, "className"> & BrandVariants & { className?: string };

export function BrandButton({ className, variant, size, ...props }: BrandButtonProps) {
  return <Button className={brandButton({ className, size, variant })} size={size} {...props} />;
}
```

`buttonVariants`, `cardVariants`, `linkVariants`, … все экспортируются из `@heroui/styles` (и реэкспортируются из компонентов).

### 6.5 Чего НЕ делать

| ❌ Нельзя | ✅ Как надо |
|---|---|
| `HeroUIProvider`, `@heroui/theme`, `framer-motion` | ничего не нужно; в v3 нет провайдера |
| Патчить `node_modules` | переопределять CSS-переменные / BEM-классы в своём CSS |
| `label`, `description`, `errorMessage` пропами | `<Label>`, `<Description>`, `<FieldError>` |
| `startContent` / `endContent` | просто `children` подряд |
| `color="primary"`, `radius="lg"` на `Button` | `variant` + `className="rounded-lg"` |
| `isLoading` | `isPending` |
| `onClick` на кнопках/ссылках | `onPress` |
| `as={Link}` | `render={...}` или `linkVariants()` + класс `.link` |
| `classNames={{ base: ... }}` (слоты v2) | один `className` + BEM-классы |
| `<input>` с классами HeroUI вручную | `<TextField><Input /></TextField>` |
| Тема на вложенном `<div>` | тема на `<html>` |
| `data-theme` и `class` с разными значениями | держать синхронно |
| Оба контроллера темы (`next-themes` + `useTheme`) | выбрать один |
| Плоские `items`/`labelKey` вместо коллекций | `<ListBox.Item>`, `Table.Row`, `Dropdown.Item` |
| `total` у `AvatarGroup` | `<AvatarGroup.Count>` |
| Свои `size`/`color` пропсы у `Select`, `Tabs`, `Input` | у них их нет: см. разделы 3.2/3.3/3.6 |

---

## 7. Чего в v3 нет и чем заменить

### 7.1 Компоненты, которых нет

| Было в v2 / ждут | В v3 | Замена |
|---|---|---|
| `HeroUIProvider` | нет | провайдер не нужен |
| `IconButton` | нет | `<Button isIconOnly aria-label="...">` или `CloseButton` |
| `Divider` | нет | `Separator` |
| `Navbar` | нет | собрать из `<header>` + `Button`/`Link`/`Dropdown` |
| `Snippet` / `Code` | нет | `<Typography type="code">` или свой `<pre>` |
| `Spacer` | нет | `className="flex-1"` / `gap-*` |
| `Image` | нет | `next/image` |
| `Radio` (v2-стиль, отдельный) | есть, но только внутри `RadioGroup` | `<RadioGroup>` + `<Radio>` |
| `Dialog` (отдельный) | нет | `Modal.Dialog` / `AlertDialog.Dialog` |
| `Popconfirm` | нет | `AlertDialog` или `Popover` |
| `Toast` / `useToast` / `ToastProvider` v2-стиля | переработано | `toast()` + `<Toast.Provider />` |
| `Menu` как публичный компонент | есть технически (`Menu`, `MenuItem`, `MenuSection`) | предпочтительно `Dropdown.*` |
| `useDisclosure` | нет | `useOverlayState` |
| `CircularProgress` | нет | `ProgressCircle` |
| `Listbox` / `Autocomplete` (старый API) | переработаны | `ListBox`, `Autocomplete`, `ComboBox` |
| `Avatar total` | нет | `<AvatarGroup.Count>` |
| `Tabs` с `size` | нет | нет размера, стилизуй через `className` |
| `Input` с `label`/`size`/`isInvalid` | нет | `TextField` + `Label`/`FieldError` |
| `Select` с `size` | нет | нет, только `variant` |
| `Button` с `radius`/`color` | нет | `variant` + `className` |
| `framer-motion`-анимации | нет | CSS-transitions/`tw-animate-css` (уже подключён в `@heroui/styles`) |

### 7.2 Пропсы, которые поменяли имя

| v2 | v3 |
|---|---|
| `isLoading` | `isPending` |
| `isOpen` + `onOpenChange` на `Modal` | `Modal.Backdrop`/`state` + `useOverlayState` |
| `startContent` / `endContent` | `children` |
| `label` / `description` / `errorMessage` | `Label` / `Description` / `FieldError` |
| `color` (на Button) | `variant` (`danger`, `danger-soft`, …) |
| `classNames` (слоты) | `className` + BEM |
| `as` | `render` |
| `onClick` | `onPress` |
| `shouldCloseOnOverlayClick` | `isDismissable` |
| `disableAnimation` | `data-reduce-motion="true"` / `motion-reduce:` |
| `selectedKeys` на `Select` | `value`/`onChange` |
| `useDisclosure` | `useOverlayState` |

### 7.3 Встроенные ограничения (запомнить)

- `Select` не имеет `size`; `Tabs` не имеет `size`; `Input`/`TextArea` — примитивы без лейбла.
- `Tabs.Indicator` нужно класть **в каждый** `Tabs.Tab` — иначе индикатор не поедет.
- `Card.Title` рендерится как `h3`; иерархию заголовков при необходимости поправляй `render`.
- `Accordion` требует `id` на `Accordion.Item`, если открываешь по `expandedKeys`.
- `Tabs.Panel` требует `id`, совпадающий с `id` таба.
- `Select.Popover` и `Dropdown.Popover` — не `Popover.Popover`, используй соответствующие вложенные части.
- `Table` всегда: `Table` → `Table.ScrollContainer` → `Table.Content` (`aria-label` обязателен) → `Header`/`Body`.

---

## 8. Мини-шпаргалка (копировать в код)

```tsx
// Кнопка
<Button variant="primary|secondary|tertiary|outline|ghost|danger|danger-soft" size="sm|md|lg" isPending isDisabled isIconOnly fullWidth onPress={...}>

// Поле
<TextField isRequired isInvalid validate={(v) => ...} name="..." type="..." variant="primary|secondary" value onChange>
  <Label>…</Label>
  <Input placeholder="…" />   {/* или <TextArea rows={4} />, <InputGroup>…</InputGroup> */}
  <Description>…</Description>
  <FieldError>…</FieldError>
</TextField>

// Чекбокс / радио / свитч
<Checkbox><Checkbox.Content><Checkbox.Control><Checkbox.Indicator /></Checkbox.Control>Текст</Checkbox.Content></Checkbox>
<RadioGroup orientation="vertical|horizontal"><Label /><Radio value="x"><Radio.Content><Radio.Control><Radio.Indicator /></Radio.Control>Текст</Radio.Content></Radio></RadioGroup>
<Switch><Switch.Control><Switch.Thumb /></Switch.Control><Switch.Content><Label /><Description /></Switch.Content></Switch>

// Селект
<Select placeholder value onChange><Label /><Select.Trigger><Select.Value /><Select.Indicator /></Select.Trigger><Select.Popover><ListBox><ListBox.Item id="1" textValue="1">1<ListBox.ItemIndicator /></ListBox.Item></ListBox></Select.Popover></Select>

// Модалка
<Modal><Button>Open</Button><Modal.Backdrop><Modal.Container size="md" placement="auto"><Modal.Dialog><Modal.CloseTrigger /><Modal.Header><Modal.Heading>Заголовок</Modal.Heading></Modal.Header><Modal.Body /><Modal.Footer><Button slot="close">OK</Button></Modal.Footer></Modal.Dialog></Modal.Container></Modal.Backdrop></Modal>

// Карточка
<Card variant="transparent|default|secondary|tertiary"><Card.Header><Card.Title /><Card.Description /></Card.Header><Card.Content /><Card.Footer /></Card>

// Тост
toast.success("Готово", { description: "…", timeout: 4000 });
<Toast.Provider placement="bottom end" />  {/* один раз в layout */}
```

---

*Источник истины: `@heroui/react@3.2.9` (`dist/components/**/index.d.ts`) и `@heroui/styles@3.2.9` (`dist/themes/default/variables.css`, `dist/themes/shared/theme.css`). Доки пакета: `node_modules/@heroui/react/docs/` (`llms.txt`, `components/*.md`, `guides/*.md`).*
