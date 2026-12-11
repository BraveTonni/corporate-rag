"use client";

import { useState } from "react";
import { Button, Tooltip, toast } from "@heroui/react";
import { Check, Copy, Info, RotateCw, ThumbsDown, ThumbsUp } from "lucide-react";
import type { Feedback, Message } from "@/lib/types";
import { duration } from "@/lib/format";

type Props = {
  message: Message;
  onRate: (id: string, value: Feedback) => void;
  onRetry: (id: string) => void;
};

export function MessageActions({ message, onRate, onRetry }: Props) {
  const [copied, setCopied] = useState(false);
  const [details, setDetails] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message.text);
      setCopied(true);
      toast.success("Ответ скопирован");
      setTimeout(() => setCopied(false), 1600);
    } catch {
      toast.danger("Браузер не дал доступ к буферу обмена");
    }
  };

  return (
    <div className="mt-2 flex flex-wrap items-center gap-0.5">
      <Tooltip>
        <Tooltip.Trigger>
          <Button variant="ghost" size="sm" isIconOnly aria-label="Скопировать ответ" onPress={copy}>
            {copied ? <Check className="size-3.5 text-success" /> : <Copy className="size-3.5" />}
          </Button>
        </Tooltip.Trigger>
        <Tooltip.Content>Скопировать</Tooltip.Content>
      </Tooltip>

      <Tooltip>
        <Tooltip.Trigger>
          <Button
            variant="ghost"
            size="sm"
            isIconOnly
            aria-label="Ответ полезен"
            onPress={() => onRate(message.id, "up")}
            className={message.feedback === "up" ? "text-success" : ""}
          >
            <ThumbsUp className="size-3.5" />
          </Button>
        </Tooltip.Trigger>
        <Tooltip.Content>Полезно</Tooltip.Content>
      </Tooltip>

      <Tooltip>
        <Tooltip.Trigger>
          <Button
            variant="ghost"
            size="sm"
            isIconOnly
            aria-label="Ответ неточен"
            onPress={() => onRate(message.id, "down")}
            className={message.feedback === "down" ? "text-danger" : ""}
          >
            <ThumbsDown className="size-3.5" />
          </Button>
        </Tooltip.Trigger>
        <Tooltip.Content>Неточно</Tooltip.Content>
      </Tooltip>

      <Tooltip>
        <Tooltip.Trigger>
          <Button
            variant="ghost"
            size="sm"
            isIconOnly
            aria-label="Сгенерировать заново"
            onPress={() => onRetry(message.id)}
          >
            <RotateCw className="size-3.5" />
          </Button>
        </Tooltip.Trigger>
        <Tooltip.Content>Заново</Tooltip.Content>
      </Tooltip>

      {message.meta ? (
        <Tooltip>
          <Tooltip.Trigger>
            <Button
              variant="ghost"
              size="sm"
              isIconOnly
              aria-label="Детали ответа"
              onPress={() => setDetails((open) => !open)}
            >
              <Info className="size-3.5" />
            </Button>
          </Tooltip.Trigger>
          <Tooltip.Content>Детали запроса</Tooltip.Content>
        </Tooltip>
      ) : null}

      {details && message.meta ? (
        <p className="ml-1 text-[11px] text-muted">
          {message.meta.model} · {duration(message.meta.latency)}
          {message.meta.tokens > 0 ? ` · ${message.meta.tokens} токенов` : ""}
          {message.meta.reason ? ` · причина: ${message.meta.reason}` : ""}
        </p>
      ) : null}
    </div>
  );
}
