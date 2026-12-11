"use client";

import Link from "next/link";
import { AlertTriangle, FileUp, Settings2, Sparkles } from "lucide-react";
import { Button } from "@heroui/react";
import type { Feedback, Message as ChatMessage } from "@/lib/types";
import { Answer } from "./Answer";
import { MessageActions } from "./MessageActions";
import { StatusLine } from "./StatusLine";

type Props = {
  message: ChatMessage;
  onRate: (id: string, value: Feedback) => void;
  onRetry: (id: string) => void;
};

function Dots() {
  return (
    <div className="flex flex-col gap-1.5" aria-hidden>
      <div className="h-3 w-2/3 animate-pulse rounded bg-subtle" />
      <div className="h-3 w-5/6 animate-pulse rounded bg-subtle" />
      <div className="h-3 w-1/2 animate-pulse rounded bg-subtle" />
    </div>
  );
}

export function Message({ message, onRate, onRetry }: Props) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2 text-[15px] leading-relaxed text-accent-foreground">
          {message.text}
        </div>
      </div>
    );
  }

  const streaming = message.status === "streaming";

  return (
    <article className="animate-rise flex gap-3">
      <div className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg bg-accent-soft text-accent-soft-foreground">
        <Sparkles className="size-3.5" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-muted">
          <span className="font-medium text-ink">Ассистент</span>
          {streaming ? <StatusLine phase={message.phase} /> : null}
          {message.status === "stopped" ? <span>ответ остановлен</span> : null}
          {message.status === "error" ? <span className="text-danger">не удалось получить ответ</span> : null}
          {message.status === "abstained" ? <span className="text-warning">нет ответа в документах</span> : null}
        </div>

        <div className="mt-1.5">
          {message.text ? (
            <Answer text={message.text} cites={message.cites} streaming={streaming} />
          ) : streaming ? (
            <Dots />
          ) : null}
        </div>

        {message.status === "abstained" ? (
          <div className="mt-2 flex flex-wrap gap-2">
            <Link href="/sources">
              <Button size="sm" variant="secondary">
                <FileUp className="size-3.5" />
                Загрузить документ
              </Button>
            </Link>
            <Link href="/settings">
              <Button size="sm" variant="tertiary">
                <Settings2 className="size-3.5" />
                Понизить порог
              </Button>
            </Link>
          </div>
        ) : null}

        {message.status === "error" ? (
          <div className="mt-2 flex items-center gap-2 rounded-lg border border-danger/40 bg-danger-soft px-3 py-2 text-[12px] text-danger-soft-foreground">
            <AlertTriangle className="size-3.5 shrink-0" />
            Модель не ответила. Попробуйте повторить запрос.
            <Button size="sm" variant="tertiary" className="ml-auto" onPress={() => onRetry(message.id)}>
              Повторить
            </Button>
          </div>
        ) : null}

        {!streaming && message.text ? <MessageActions message={message} onRate={onRate} onRetry={onRetry} /> : null}
      </div>
    </article>
  );
}
