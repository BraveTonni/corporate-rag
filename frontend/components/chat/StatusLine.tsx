"use client";

import { Loader2, PenLine, Search, SlidersHorizontal } from "lucide-react";
import type { Phase } from "@/lib/types";

const STEPS: { phase: Phase; label: string; icon: typeof Search }[] = [
  { phase: "retrieving", label: "Ищу в документах", icon: Search },
  { phase: "reranking", label: "Переранжирую результаты", icon: SlidersHorizontal },
  { phase: "generating", label: "Печатаю ответ", icon: PenLine },
];

export function StatusLine({ phase }: { phase?: Phase | undefined }) {
  const active = STEPS.findIndex((step) => step.phase === phase);

  return (
    <div className="flex flex-wrap items-center gap-2 text-[12px] text-muted" role="status">
      <Loader2 className="size-3.5 animate-spin" />
      {STEPS.map((step, index) => {
        const Icon = step.icon;
        const current = index === active;
        const passed = index < active;
        return (
          <span
            key={step.phase}
            className={
              current
                ? "flex items-center gap-1 text-ink"
                : passed
                  ? "flex items-center gap-1 text-success"
                  : "flex items-center gap-1 opacity-60"
            }
          >
            <Icon className="size-3" />
            {step.label}
            {index < STEPS.length - 1 ? <span className="px-0.5 opacity-40">→</span> : null}
          </span>
        );
      })}
    </div>
  );
}
