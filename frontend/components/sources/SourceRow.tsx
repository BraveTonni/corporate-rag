"use client";

import Link from "next/link";
import { FileText, RefreshCw, Trash2 } from "lucide-react";
import { Button, Tooltip } from "@heroui/react";
import type { Doc } from "@/lib/types";
import { date, bytes } from "@/lib/format";
import { enterpriseName } from "@/lib/scope";
import { StatusBadge } from "./StatusBadge";

type Props = {
  doc: Doc;
  onReindex: (doc: Doc) => void;
  onDelete: (doc: Doc) => void;
};

export function SourceRow({ doc, onReindex, onDelete }: Props) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border border-line bg-layer-1 px-4 py-3 transition-colors hover:bg-layer-2 md:flex-row md:items-center">
      <Link href={`/sources/${doc.id}`} className="flex min-w-0 flex-1 items-center gap-3 focus-visible:outline-none">
        <div className="grid size-9 shrink-0 place-items-center rounded-lg bg-subtle text-muted">
          <FileText className="size-4" />
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-medium">{doc.name}</p>
          <p className="truncate text-[11px] text-muted">
            {enterpriseName(doc.enterpriseId)} · {doc.kind.toUpperCase()} · {bytes(doc.size)} · {doc.pages} стр. ·{" "}
            {doc.chunks.length} фрагментов
          </p>
          {doc.status === "failed" && doc.error ? (
            <p className="mt-0.5 line-clamp-1 text-[11px] text-danger">{doc.error}</p>
          ) : null}
        </div>
      </Link>

      <div className="flex items-center gap-2 md:gap-3">
        <StatusBadge status={doc.status} progress={doc.progress} />
        <span className="hidden w-24 shrink-0 text-[11px] text-muted tabular-nums md:block">{date(doc.addedAt)}</span>
        <div className="flex items-center gap-0.5">
          <Tooltip>
            <Tooltip.Trigger>
              <Button
                variant="ghost"
                size="sm"
                isIconOnly
                aria-label="Переиндексировать"
                onPress={() => onReindex(doc)}
              >
                <RefreshCw className="size-3.5" />
              </Button>
            </Tooltip.Trigger>
            <Tooltip.Content>Переиндексировать</Tooltip.Content>
          </Tooltip>
          <Tooltip>
            <Tooltip.Trigger>
              <Button variant="ghost" size="sm" isIconOnly aria-label="Удалить документ" onPress={() => onDelete(doc)}>
                <Trash2 className="size-3.5 text-danger" />
              </Button>
            </Tooltip.Trigger>
            <Tooltip.Content>Удалить</Tooltip.Content>
          </Tooltip>
        </div>
      </div>
    </div>
  );
}
