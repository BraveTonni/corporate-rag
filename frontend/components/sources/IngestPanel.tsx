"use client";

import { ProgressBar, Spinner } from "@heroui/react";
import type { Doc } from "@/lib/types";

export function IngestPanel({ docs }: { docs: Doc[] }) {
  if (!docs.length) return null;

  return (
    <section className="rounded-lg border border-line bg-layer-1 p-3">
      <div className="mb-2 flex items-center gap-2 text-[12px] font-medium">
        <Spinner size="sm" />В обработке: <span className="font-mono tabular-nums">{docs.length}</span>
      </div>
      <div className="flex flex-col gap-2.5">
        {docs.map((doc) => (
          <div key={doc.id} className="flex flex-col gap-1">
            <div className="flex items-center justify-between gap-3 text-[12px]">
              <span className="truncate">{doc.name}</span>
              <span className="shrink-0 text-muted">{doc.stage}</span>
            </div>
            <ProgressBar aria-label={`Индексация ${doc.name}`} value={doc.progress} size="sm">
              <ProgressBar.Track>
                <ProgressBar.Fill />
              </ProgressBar.Track>
            </ProgressBar>
          </div>
        ))}
      </div>
    </section>
  );
}
