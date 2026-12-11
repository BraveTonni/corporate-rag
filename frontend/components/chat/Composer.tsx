"use client";

import { useLayoutEffect, type RefObject } from "react";
import { ArrowUp, Square } from "lucide-react";
import { Button, Tooltip } from "@heroui/react";
import { Keycap } from "@/components/ui/Keycap";

const MAX_HEIGHT = 180;

type Props = {
  value: string;
  streaming: boolean;
  onChange: (value: string) => void;
  onSend: () => void;
  onStop: () => void;
  inputRef: RefObject<HTMLTextAreaElement | null>;
};

export function Composer({ value, streaming, onChange, onSend, onStop, inputRef }: Props) {
  useLayoutEffect(() => {
    const element = inputRef.current;
    if (!element) return;
    element.style.height = "0px";
    element.style.height = `${Math.min(element.scrollHeight, MAX_HEIGHT)}px`;
    element.style.overflowY = element.scrollHeight > MAX_HEIGHT ? "auto" : "hidden";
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
      <div className="mx-auto w-full max-w-3xl">
        <div className="flex items-end gap-2 rounded-xl border border-line bg-layer-1 p-2 focus-within:border-line-strong">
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
            className="max-h-[180px] min-h-9 flex-1 resize-none overflow-y-hidden bg-transparent px-2 py-1.5 text-[15px] leading-relaxed outline-none placeholder:text-muted"
          />
          {streaming ? (
            <Tooltip>
              <Tooltip.Trigger>
                <Button variant="secondary" isIconOnly aria-label="Остановить ответ" onPress={onStop} className="press">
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
              className="press"
            >
              <ArrowUp className="size-4" />
            </Button>
          )}
        </div>
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-muted">
          <span className="flex items-center gap-1.5">
            <Keycap>Enter</Keycap> отправить
            <span className="text-line-strong">·</span>
            <Keycap>Shift+Enter</Keycap> новая строка
          </span>
          <span className="hidden items-center gap-1.5 sm:flex">
            <Keycap>/</Keycap> фокус
            <Keycap>Esc</Keycap> остановить
          </span>
        </div>
      </div>
    </div>
  );
}
