"use client";

import { Search } from "lucide-react";
import { cn } from "@heroui/react";
import type { DocStatus } from "@/lib/types";

const FILTERS: { id: DocStatus | "all"; label: string }[] = [
  { id: "all", label: "Все" },
  { id: "ready", label: "Готовые" },
  { id: "processing", label: "Индексация" },
  { id: "failed", label: "Ошибки" },
];

type Props = {
  query: string;
  status: DocStatus | "all";
  onQuery: (value: string) => void;
  onStatus: (value: DocStatus | "all") => void;
};

export function SourcesToolbar({ query, status, onQuery, onStatus }: Props) {
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
      <div className="flex h-9 flex-1 items-center gap-2 rounded-lg border border-line bg-layer-1 px-2.5 focus-within:border-line-strong">
        <Search className="size-4 shrink-0 text-muted" />
        <input
          value={query}
          onChange={(event) => onQuery(event.target.value)}
          placeholder="Поиск по названию"
          aria-label="Поиск по документам"
          className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
        />
      </div>
      <div className="flex flex-wrap gap-1">
        {FILTERS.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => onStatus(item.id)}
            aria-pressed={status === item.id}
            className={cn(
              "rounded-lg px-2.5 py-1.5 text-[12px] transition-colors focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none",
              status === item.id ? "bg-subtle font-medium text-ink" : "text-muted hover:bg-subtle hover:text-ink",
            )}
          >
            {item.label}
          </button>
        ))}
      </div>
    </div>
  );
}
