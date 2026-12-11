import { Check, Clock, Loader2, RefreshCw, TriangleAlert } from "lucide-react";
import type { DocStatus } from "@/lib/types";
import { percent } from "@/lib/format";

const MAP = {
  queued: { label: "В очереди", icon: Clock, tone: "text-muted" },
  processing: { label: "Индексация", icon: Loader2, tone: "text-warning" },
  ready: { label: "Готов", icon: Check, tone: "text-success" },
  failed: { label: "Ошибка", icon: TriangleAlert, tone: "text-danger" },
  stale: { label: "Устарел", icon: RefreshCw, tone: "text-warning" },
} as const;

export function StatusBadge({ status, progress }: { status: DocStatus; progress?: number }) {
  const item = MAP[status];
  const Icon = item.icon;

  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 text-[11px]">
      <Icon className={`size-3.5 ${item.tone} ${status === "processing" ? "animate-spin" : ""}`} />
      <span className="text-ink-secondary">{item.label}</span>
      {status === "processing" && progress !== undefined ? (
        <span className="font-mono text-[10px] text-muted tabular-nums">{percent(progress / 100)}</span>
      ) : null}
    </span>
  );
}
