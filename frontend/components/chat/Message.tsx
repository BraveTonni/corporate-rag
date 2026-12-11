"use client";

import Link from "next/link";
import { AlertTriangle, FileUp, Settings2 } from "lucide-react";
import { Button } from "@heroui/react";
import { Mark } from "@/components/brand/Mark";
import type { Feedback, Message as ChatMessage } from "@/lib/types";
import { Answer } from "./Answer";
import { MessageActions } from "./MessageActions";
import { StatusLine } from "./StatusLine";

type Props = {
  message: ChatMessage;
  onRate: (id: string, value: Feedback) => void;
  onRetry: (id: string) => void;
};

export function Message({ message, onRate, onRetry }: Props) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-xl rounded-br-md bg-layer-2 px-4 py-2 text-[15px] leading-relaxed">
          {message.text}
        </div>
      </div>
    );
  }

  const streaming = message.status === "streaming";

  return (
    <article className="flex animate-rise gap-3">
      <Mark className="mt-1 size-4 shrink-0 text-accent" />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-muted">
          <span className="font-medium text-ink">Ассистент</span>
          {streaming ? <StatusLine phase={message.phase} /> : null}
          {message.status === "stopped" ? <span>ответ остановлен</span> : null}
          {message.status === "error" ? <span className="text-danger">не удалось получить ответ</span> : null}
          {message.status === "abstained" ? <span className="text-warning">нет ответа в документах</span> : null}
        </div>

        {message.text ? (
          <div className="mt-1.5">
            <Answer text={message.text} cites={message.cites} streaming={streaming} />
          </div>
        ) : null}

        {message.status === "abstained" ? (
          <div className="mt-3 flex flex-wrap gap-2">
            <Link href="/sources">
              <Button size="sm" variant="secondary">
                <FileUp className="size-3.5" />
                Загрузить документ
              </Button>
            </Link>
            <Link href="/sources">
              <Button size="sm" variant="tertiary">
                <Settings2 className="size-3.5" />
                Открыть базу знаний
              </Button>
            </Link>
          </div>
        ) : null}

        {message.status === "error" ? (
          <div className="mt-3 flex items-center gap-2 rounded-lg border border-danger/30 bg-danger-soft/40 px-3 py-2 text-[12px]">
            <AlertTriangle className="size-3.5 shrink-0 text-danger" />
            <span>Модель не ответила. Попробуйте ещё раз.</span>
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
