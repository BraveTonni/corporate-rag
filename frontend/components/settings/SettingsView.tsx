"use client";

import { Check } from "lucide-react";
import { Description, Input, Label, ListBox, Select, Switch, TextArea, TextField } from "@heroui/react";
import { useStore } from "@/lib/store";
import { MODELS } from "@/lib/config";
import { DangerZone } from "./DangerZone";
import { ParamSlider } from "./ParamSlider";
import { PresetPicker } from "./PresetPicker";
import { Section } from "./Section";

export function SettingsView() {
  const { settings, update, mode, capabilities } = useStore();

  return (
    <div className="flex h-full flex-col">
      <header className="shrink-0 border-b border-line px-4 py-3 md:px-8">
        <div className="flex items-center gap-2">
          <h1 className="text-[15px] font-medium">Настройки</h1>
          <span className="ml-auto flex items-center gap-1 text-[11px] text-muted">
            <Check className="size-3 text-success" />
            Сохраняется автоматически
          </span>
        </div>
        <p className="mt-1 text-[12px] text-muted">
          Параметры поиска и генерации применяются к следующему ответу во всех диалогах.
        </p>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-8">
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-3">
          {mode === "backend" ? (
            <div className="rounded-lg border border-line bg-layer-1 px-3 py-2 text-[12px] leading-relaxed text-muted">
              Серверный режим: на backend уходят вопрос и Top-K. Модель, температура и системный промпт задаются
              окружением API. LLM: {capabilities?.llm_configured ? "подключена" : "ключ не настроен"} · MinerU:{" "}
              {capabilities?.mineru_configured ? "подключён" : "не настроен"}.
            </div>
          ) : null}

          <Section
            title="Пресеты"
            description="Быстрые сочетания поиска. Ручная правка полей ниже снимает выбор пресета."
          >
            <PresetPicker settings={settings} onApply={update} />
          </Section>

          <Section
            title="Поиск по документам"
            description="Сколько фрагментов доставать из индекса и насколько строго отсекать нерелевантное."
          >
            <ParamSlider
              label="Top-K"
              value={settings.topK}
              min={1}
              max={20}
              step={1}
              format={(value) => `${value} фрагментов`}
              hint="Сколько фрагментов показывать модели. Больше — полнее, но медленнее и выше риск шума."
              onChange={(value) => update({ topK: value })}
            />
            <ParamSlider
              label="Порог релевантности"
              value={settings.threshold}
              min={0}
              max={1}
              step={0.01}
              format={(value) => value.toFixed(2)}
              hint="Ниже — больше находок, выше — точнее. При отсутствии фрагментов выше порога ассистент честно откажется отвечать."
              onChange={(value) => update({ threshold: value })}
            />
            <Switch isSelected={settings.rerank} onChange={(value) => update({ rerank: value })}>
              <Switch.Control>
                <Switch.Thumb />
              </Switch.Control>
              <Switch.Content>
                <Label>Переранжирование</Label>
                <Description>Точнее выбирает лучшие фрагменты, но добавляет 0.2–0.4 с задержки.</Description>
              </Switch.Content>
            </Switch>
          </Section>

          <Section
            title="Нарезка документов"
            description="Размер фрагмента и перекрытие. Применяется к новым документам и при переиндексации."
          >
            <ParamSlider
              label="Размер фрагмента"
              value={settings.chunkSize}
              min={200}
              max={2000}
              step={32}
              format={(value) => `${value} токенов`}
              hint="Мелкие фрагменты — точнее цитаты, крупные — больше контекста. Смена размера требует переиндексации."
              onChange={(value) => update({ chunkSize: value })}
            />
            <ParamSlider
              label="Перекрытие"
              value={settings.overlap}
              min={0}
              max={256}
              step={16}
              format={(value) => `${value} токенов`}
              hint="Перекрытие соседних фрагментов, чтобы не терять смысл на границе. Должно быть меньше размера фрагмента."
              onChange={(value) => update({ overlap: Math.min(value, settings.chunkSize - 100) })}
            />
          </Section>

          <Section title="Генерация" description="Модель и параметры ответа.">
            <div className="flex flex-col gap-1.5">
              <span className="text-[13px] font-medium">Модель</span>
              <Select
                aria-label="Модель генерации"
                value={settings.model}
                onChange={(value) => update({ model: String(value ?? "rag-base") })}
              >
                <Select.Trigger className="h-9 gap-2 rounded-lg bg-subtle px-2.5 text-sm">
                  <Select.Value />
                  <Select.Indicator />
                </Select.Trigger>
                <Select.Popover>
                  <ListBox>
                    {MODELS.map((model) => (
                      <ListBox.Item key={model.id} id={model.id} textValue={model.label}>
                        {model.label}
                        <ListBox.ItemIndicator />
                      </ListBox.Item>
                    ))}
                  </ListBox>
                </Select.Popover>
              </Select>
            </div>

            <ParamSlider
              label="Temperature"
              value={settings.temperature}
              min={0}
              max={1}
              step={0.1}
              format={(value) => value.toFixed(1)}
              hint="Разброс формулировок. Для ответов по документам держите низкой."
              onChange={(value) => update({ temperature: Number(value.toFixed(1)) })}
            />

            <TextField
              value={String(settings.maxTokens)}
              onChange={(value) => {
                const next = Number(value.replace(/\D/g, ""));
                update({ maxTokens: Math.max(128, Math.min(4096, next || 128)) });
              }}
            >
              <Label>Максимальная длина ответа</Label>
              <Input inputMode="numeric" />
              <Description>128–4096 токенов.</Description>
            </TextField>
          </Section>

          <Section
            title="Системный промпт"
            description="Инструкции модели: только по документам, честный отказ, ссылки номерами."
          >
            <TextField value={settings.prompt} onChange={(value) => update({ prompt: value })}>
              <Label>Промпт</Label>
              <TextArea rows={5} />
              <Description>{settings.prompt.length} из 4000 символов</Description>
            </TextField>
          </Section>

          <DangerZone />
        </div>
      </div>
    </div>
  );
}
