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
  const [hiddenFor, setHiddenFor] = useState<string | null>(null);
  const wide = useMedia("(min-width: 1280px)");
  const sheets = useOverlayState();
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const messages = active?.messages ?? [];
  const streaming = messages.some((message) => message.status === "streaming");
  const lastAnswer = [...messages].reverse().find((message) => message.role === "assistant");
  const cites = lastAnswer?.cites ?? [];
  const hasCites = cites.length > 0;
  const open = wide && hasCites && hiddenFor !== lastAnswer?.id;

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
    if (!hasCites) return;
    if (!wide) {
      sheets.open();
      return;
    }
    setHiddenFor((current) => (current === lastAnswer?.id ? null : (lastAnswer?.id ?? null)));
  };

  return (
    <div className="flex h-full min-h-0">
      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-3 md:px-4">
          <h1 className="truncate text-sm font-medium">{active?.title ?? "Новый чат"}</h1>
          <span className="hidden shrink-0 text-[12px] text-muted sm:inline">{scopeLabel(scope)}</span>
          <div className="ml-auto flex items-center gap-1">
            {hasCites ? (
              <Tooltip>
                <Tooltip.Trigger>
                  <Button
                    variant="ghost"
                    size="sm"
                    isIconOnly
                    aria-label="Источники ответа"
                    aria-expanded={open}
                    onPress={toggle}
                  >
                    <PanelRight className="size-4" />
                  </Button>
                </Tooltip.Trigger>
                <Tooltip.Content>Источники ответа</Tooltip.Content>
              </Tooltip>
            ) : null}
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

      <div className="sources-panel hidden xl:flex" data-open={open} aria-hidden={!open} inert={!open}>
        <div className="sources-inner flex h-full shrink-0 flex-col border-l border-line bg-layer-1">
          <SourcesPanel cites={cites} />
        </div>
      </div>

      <Drawer state={sheets}>
        <Drawer.Backdrop>
          <Drawer.Content placement="right" className="w-[340px] bg-layer-1">
            <Drawer.Dialog>
              <Drawer.CloseTrigger />
              <Drawer.Header>
                <Drawer.Heading>Источники</Drawer.Heading>
              </Drawer.Header>
              <Drawer.Body className="px-4 py-2">
                <SourcesList cites={cites} />
              </Drawer.Body>
            </Drawer.Dialog>
          </Drawer.Content>
        </Drawer.Backdrop>
      </Drawer>
    </div>
  );
}
