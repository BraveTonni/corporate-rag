"use client";

import { ScrollShadow } from "@heroui/react";
import type { Cite } from "@/lib/types";
import { SourceCard } from "./SourceCard";

export function SourcesList({ cites }: { cites: Cite[] }) {
  return (
    <ol className="divide-y divide-line">
      {cites.map((cite, index) => (
        <SourceCard key={cite.chunkId} cite={cite} order={index} />
      ))}
    </ol>
  );
}

export function SourcesPanel({ cites }: { cites: Cite[] }) {
  return (
    <>
      <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-4">
        <h2 className="text-[13px] font-medium">Источники</h2>
        <span className="font-mono text-[10px] text-muted tabular-nums">{cites.length}</span>
      </header>
      <ScrollShadow className="min-h-0 flex-1 px-4" hideScrollBar>
        <SourcesList cites={cites} />
      </ScrollShadow>
    </>
  );
}
