"use client";

import { useEffect, useRef } from "react";
import { ArrowUp, Square } from "lucide-react";
import { Button, Tooltip } from "@heroui/react";

type Props = {
  value: string;
  streaming: boolean;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  inputRef: React.RefObject<HTMLTextAreaElement | null>;
};

export function Composer({ value, streaming, onChange, onSend, onStop, inputRef }: Props) {
  const grow = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = inputRef.current;
    if (!element) return;
    element.style.height = "0px";
    element.style.height = `${Math.min(element.scrollHeight, 180)}px`;
  }, [value, inputRef]);

  const submit = () => {
    if (streaming) {
      onStop();
      return;
    }
    if (value.trim()) onSend();
  };

  return (
    <div className="shrink-0 border-t border-line bg-canvas px-3 py-3 md:px-6">
      <div ref={grow} className="mx-auto w-full max-w-3xl">
        <div className="flex items-end gap-2 rounded-2xl border border-line bg-layer-1 p-2 shadow-surface focus-within:border-accent">
          <textarea
            ref={inputRef}
            value={value}
            rows={1}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                submit();
              }
            }}
            aria-label="Вопрос по документам"
            placeholder="Спросите про документы предприятий и группы…"
            className="max-h-[180px] min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-[15px] leading-relaxed outline-none placeholder:text-muted"
          />
          {streaming ? (
            <Tooltip>
              <Tooltip.Trigger>
                <Button variant="secondary" isIconOnly aria-label="Остановить ответ" onPress={onStop}>
                  <Square className="size-4 fill-current" />
                </Button>
              </Tooltip.Trigger>
              <Tooltip.Content>Остановить (Esc)</Tooltip.Content>
            </Tooltip>
          ) : (
            <Button
              variant="primary"
              isIconOnly
              aria-label="Отправить вопрос"
              isDisabled={!value.trim()}
              onPress={submit}
              className="spring-press"
            >
              <ArrowUp className="size-4" />
            </Button>
          )}
        </div>
        <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-muted">
          <span>Enter — отправить · Shift+Enter — новая строка</span>
          <span className="hidden sm:inline">/ — фокус на поле · Esc — остановить</span>
        </div>
      </div>
    </div>
  );
}
