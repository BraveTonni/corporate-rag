"use client";

import { useEffect, useRef, useState } from "react";
import { Copy, Hash } from "lucide-react";
import { Button, ScrollShadow, toast } from "@heroui/react";
import { cn } from "@heroui/react";
import type { Chunk } from "@/lib/types";

type Props = {
  chunks: Chunk[];
  activeId?: string | undefined;
};

export function ChunkList({ chunks, activeId }: Props) {
  const active = useRef<HTMLElement>(null);
  const [copied, setCopied] = useState<string | null>(null);

  useEffect(() => {
    if (active.current) active.current.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [activeId]);

  const copy = async (id: string) => {
    try {
      await navigator.clipboard.writeText(id);
      setCopied(id);
      toast.success("ID фрагмента скопирован");
      setTimeout(() => setCopied(null), 1500);
    } catch {
      toast.danger("Браузер не дал доступ к буферу обмена");
    }
  };

  if (!chunks.length) {
    return (
      <p className="rounded-lg border border-dashed border-line px-4 py-8 text-center text-[12px] text-muted">
        Фрагменты не найдены.
      </p>
    );
  }

  return (
    <ScrollShadow className="flex flex-col gap-2 pb-6">
      {chunks.map((chunk) => {
        const isActive = chunk.id === activeId;
        return (
          <article
            key={chunk.id}
            ref={isActive ? active : undefined}
            className={cn(
              "rounded-lg border p-3 transition-colors",
              isActive
                ? "border-accent/50 bg-accent-soft/30"
                : "border-line bg-layer-1 hover:border-line-strong hover:bg-layer-2",
            )}
          >
            <header className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-muted">
              <span className="font-medium text-ink">Фрагмент {chunk.index + 1}</span>
              <span className="font-mono text-[10px]">стр. {chunk.page}</span>
              <span className="truncate">· {chunk.section}</span>
              <span className="font-mono text-[10px] tabular-nums">· {chunk.tokens} токенов</span>
              <Button
                variant="ghost"
                size="sm"
                className="ml-auto h-6 min-w-0 gap-1 px-1.5 font-mono text-[10px]"
                aria-label="Скопировать ID фрагмента"
                onPress={() => void copy(chunk.id)}
              >
                {copied === chunk.id ? <Copy className="size-3" /> : <Hash className="size-3" />}
                {copied === chunk.id ? "Скопировано" : chunk.id.slice(-6)}
              </Button>
            </header>
            <p className="mt-1.5 text-[13px] leading-relaxed whitespace-pre-line">{chunk.text}</p>
          </article>
        );
      })}
    </ScrollShadow>
  );
}
