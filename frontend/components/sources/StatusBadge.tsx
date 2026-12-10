import { Check, Clock, Loader2, RefreshCw, TriangleAlert } from "lucide-react";
import type { DocStatus } from "@/lib/types";
import { percent } from "@/lib/format";

const MAP = {
  queued: { label: "В очереди", icon: Clock, className: "bg-subtle text-muted" },
  processing: { label: "Индексация", icon: Loader2, className: "bg-warning-soft text-warning-soft-foreground" },
  ready: { label: "Готов", icon: Check, className: "bg-success-soft text-success-soft-foreground" },
  failed: { label: "Ошибка", icon: TriangleAlert, className: "bg-danger-soft text-danger-soft-foreground" },
  stale: { label: "Устарел", icon: RefreshCw, className: "bg-warning-soft text-warning-soft-foreground" },
} as const;

export function StatusBadge({ status, progress }: { status: DocStatus; progress?: number }) {
  const item = MAP[status];
  const Icon = item.icon;

  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-md px-2 py-1 text-[11px] font-medium ${item.className}`}
    >
      <Icon className={status === "processing" ? "size-3 animate-spin" : "size-3"} />
      {item.label}
      {status === "processing" && progress !== undefined ? (
        <span className="tabular-nums">{percent(progress / 100)}</span>
      ) : null}
    </span>
  );
}
