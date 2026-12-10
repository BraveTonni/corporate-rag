"use client";

import { useMemo, useState } from "react";
import { Database } from "lucide-react";
import { Button } from "@heroui/react";
import type { Doc, DocStatus } from "@/lib/types";
import { useStore } from "@/lib/store";
import { scopeLabel } from "@/lib/scope";
import { plural } from "@/lib/format";
import { DeleteDialog } from "./DeleteDialog";
import { IngestPanel } from "./IngestPanel";
import { SourceRow } from "./SourceRow";
import { SourcesToolbar } from "./SourcesToolbar";
import { UploadZone } from "./UploadZone";

export function SourcesView() {
  const { scoped, scope, upload, reindex, removeDoc } = useStore();
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<DocStatus | "all">("all");
  const [target, setTarget] = useState<Doc | null>(null);

  const active = scoped.filter((doc) => doc.status === "processing" || doc.status === "queued");
  const visible = useMemo(
    () =>
      scoped.filter((doc) => {
        const byStatus =
          status === "all" || doc.status === status || (status === "processing" && doc.status === "queued");
        const byQuery = doc.name.toLowerCase().includes(query.trim().toLowerCase());
        return byStatus && byQuery;
      }),
    [scoped, status, query],
  );

  return (
    <div className="flex h-full flex-col">
      <header className="shrink-0 border-b border-line px-4 py-4 md:px-8">
        <div className="flex flex-wrap items-center gap-2">
          <Database className="size-4 text-muted" />
          <h1 className="text-base font-semibold">База знаний</h1>
          <span className="rounded-md bg-subtle px-1.5 py-0.5 text-[11px] text-muted">{scopeLabel(scope)}</span>
          <span className="ml-auto text-[12px] text-muted">
            {scoped.length} {plural(scoped.length, "документ", "документа", "документов")}
          </span>
        </div>
        <div className="mt-3">
          <UploadZone scope={scope} onUpload={upload} />
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-8">
        <div className="flex flex-col gap-3">
          <IngestPanel docs={active} />
          <SourcesToolbar query={query} status={status} onQuery={setQuery} onStatus={setStatus} />

          {visible.length ? (
            <div className="flex flex-col gap-2">
              {visible.map((doc) => (
                <SourceRow key={doc.id} doc={doc} onReindex={(item) => void reindex(item.id)} onDelete={setTarget} />
              ))}
            </div>
          ) : (
            <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-line py-12 text-center">
              <Database className="size-6 text-muted" />
              <p className="text-sm font-medium">Документы не найдены</p>
              <p className="max-w-sm text-[12px] text-muted">
                {scoped.length
                  ? "Измените запрос или фильтр статуса."
                  : "В этой области пока нет документов. Загрузите первый файл или выберите другое предприятие в шапке."}
              </p>
              {query || status !== "all" ? (
                <Button
                  variant="tertiary"
                  size="sm"
                  onPress={() => {
                    setQuery("");
                    setStatus("all");
                  }}
                >
                  Сбросить фильтры
                </Button>
              ) : null}
            </div>
          )}
        </div>
      </div>

      <DeleteDialog doc={target} onClose={() => setTarget(null)} onConfirm={(doc) => removeDoc(doc.id)} />
    </div>
  );
}
