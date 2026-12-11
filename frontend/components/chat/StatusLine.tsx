"use client";

import { Loader2 } from "lucide-react";
import type { Phase } from "@/lib/types";

const STEPS: { phase: Phase; label: string }[] = [
  { phase: "retrieving", label: "Ищу в документах" },
  { phase: "reranking", label: "Переранжирую" },
  { phase: "generating", label: "Печатаю ответ" },
];

export function StatusLine({ phase }: { phase?: Phase | undefined }) {
  const active = Math.max(
    STEPS.findIndex((step) => step.phase === phase),
    0,
  );

  return (
    <span className="flex items-center gap-2" role="status">
      <Loader2 className="size-3.5 animate-spin" />
      <span>{STEPS[active]?.label}</span>
      <span className="flex items-center gap-1" aria-hidden>
        {STEPS.map((step, index) => (
          <span
            key={step.phase}
            className={
              index <= active
                ? "h-1 w-4 rounded-full bg-accent transition-colors duration-200"
                : "h-1 w-4 rounded-full bg-line-strong transition-colors duration-200"
            }
          />
        ))}
      </span>
    </span>
  );
}
