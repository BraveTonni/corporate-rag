"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Drawer, Tooltip, useOverlayState } from "@heroui/react";
import { PanelRight, SquarePen } from "lucide-react";
import { useStore } from "@/lib/store";
import { scopeLabel } from "@/lib/scope";
import { useMedia } from "@/hooks/useMedia";
import { Composer } from "./Composer";
import { MessageList } from "./MessageList";
import { SourcesList, SourcesPanel } from "./SourcesPanel";

export function ChatView() {
  const { active, scope, send, stop, retry, rate, newThread } = useStore();
  const [value, setValue] = useState("");
  const [panel, setPanel] = useState(true);
  const wide = useMedia("(min-width: 1280px)");
  const sheets = useOverlayState();
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const messages = active?.messages ?? [];
  const streaming = messages.some((message) => message.status === "streaming");
  const lastAnswer = [...messages].reverse().find((message) => message.role === "assistant");
  const cites = lastAnswer?.cites ?? [];

  const ask = (question: string) => {
    send(question);
    setValue("");
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing = target ? ["INPUT", "TEXTAREA"].includes(target.tagName) || target.isContentEditable : false;
      if (event.key === "/" && !typing) {
        event.preventDefault();
        inputRef.current?.focus();
      }
      if (event.key === "Escape" && streaming) {
        event.preventDefault();
        stop();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [streaming, stop]);

  const toggle = () => {
    if (wide) setPanel((open) => !open);
    else sheets.open();
  };

  return (
    <div className="flex h-full min-h-0">
      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-3 md:px-4">
          <h1 className="truncate text-sm font-medium">{active?.title ?? "Новый чат"}</h1>
          <span className="hidden shrink-0 rounded-md bg-subtle px-1.5 py-0.5 text-[11px] text-muted sm:inline">
            {scopeLabel(scope)}
          </span>
          <div className="ml-auto flex items-center gap-1">
            <Tooltip>
              <Tooltip.Trigger>
                <Button variant="ghost" size="sm" isIconOnly aria-label="Источники ответа" onPress={toggle}>
                  <PanelRight className="size-4" />
                </Button>
              </Tooltip.Trigger>
              <Tooltip.Content>Источники ответа</Tooltip.Content>
            </Tooltip>
            <Tooltip>
              <Tooltip.Trigger>
                <Button variant="ghost" size="sm" isIconOnly aria-label="Новый чат" onPress={newThread}>
                  <SquarePen className="size-4" />
                </Button>
              </Tooltip.Trigger>
              <Tooltip.Content>Новый чат</Tooltip.Content>
            </Tooltip>
          </div>
        </header>

        <div className="min-h-0 flex-1">
          <MessageList messages={messages} onAsk={ask} onRate={rate} onRetry={retry} />
        </div>

        <Composer
          value={value}
          streaming={streaming}
          onChange={setValue}
          onSend={() => ask(value)}
          onStop={stop}
          inputRef={inputRef}
        />
      </section>

      {panel ? <SourcesPanel cites={cites} /> : null}

      <Drawer state={sheets}>
        <Drawer.Backdrop>
          <Drawer.Content placement="right" className="w-[340px] bg-layer-1">
            <Drawer.Dialog>
              <Drawer.CloseTrigger />
              <Drawer.Header>
                <Drawer.Heading>Источники</Drawer.Heading>
              </Drawer.Header>
              <Drawer.Body className="p-3">
                <SourcesList cites={cites} />
              </Drawer.Body>
            </Drawer.Dialog>
          </Drawer.Content>
        </Drawer.Backdrop>
      </Drawer>
    </div>
  );
}
