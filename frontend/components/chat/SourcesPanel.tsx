"use client";

import { FileSearch } from "lucide-react";
import { ScrollShadow } from "@heroui/react";
import type { Cite } from "@/lib/types";
import { SourceCard } from "./SourceCard";

export function SourcesList({ cites }: { cites: Cite[] }) {
  if (!cites.length) {
    return (
      <div className="flex flex-col items-center gap-2 px-4 py-10 text-center text-muted">
        <FileSearch className="size-6" />
        <p className="text-[12px] leading-relaxed">
          Источники появятся здесь, когда ассистент найдёт фрагменты в документах вашей области.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      {cites.map((cite) => (
        <SourceCard key={cite.chunkId} cite={cite} />
      ))}
    </div>
  );
}

export function SourcesPanel({ cites }: { cites: Cite[] }) {
  return (
    <aside className="hidden w-[340px] shrink-0 flex-col border-l border-line bg-layer-1 xl:flex">
      <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-4">
        <h2 className="text-sm font-medium">Источники</h2>
        <span className="rounded-md bg-subtle px-1.5 text-[11px] text-muted">{cites.length}</span>
      </header>
      <ScrollShadow className="min-h-0 flex-1 p-3" hideScrollBar>
        <SourcesList cites={cites} />
      </ScrollShadow>
    </aside>
  );
}
