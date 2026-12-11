"use client";

import { useEffect, useRef } from "react";
import type { Feedback, Message as ChatMessage } from "@/lib/types";
import { EmptyChat } from "./EmptyChat";
import { Message } from "./Message";

type Props = {
  messages: ChatMessage[];
  onAsk: (question: string) => void;
  onRate: (id: string, value: Feedback) => void;
  onRetry: (id: string) => void;
};

export function MessageList({ messages, onAsk, onRate, onRetry }: Props) {
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  const last = messages.at(-1);
  const signature = `${messages.length}:${last?.text.length ?? 0}`;

  useEffect(() => {
    const element = scroller.current;
    if (element && stick.current) {
      element.scrollTop = element.scrollHeight;
    }
  }, [signature]);

  if (!messages.length) {
    return (
      <div className="h-full overflow-y-auto">
        <EmptyChat onAsk={onAsk} />
      </div>
    );
  }

  const announce =
    last?.status === "streaming"
      ? "Ассистент готовит ответ"
      : last?.role === "assistant"
        ? `Ответ готов, источников: ${last.cites.length}`
        : "";

  return (
    <div
      ref={scroller}
      onScroll={() => {
        const element = scroller.current;
        if (!element) return;
        stick.current = element.scrollHeight - element.scrollTop - element.clientHeight < 120;
      }}
      className="h-full overflow-y-auto"
    >
      <div role="log" aria-label="Диалог" className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-6">
        {messages.map((message) => (
          <Message key={message.id} message={message} onRate={onRate} onRetry={onRetry} />
        ))}
      </div>
      <p className="sr-only" aria-live="polite">
        {announce}
      </p>
    </div>
  );
}
