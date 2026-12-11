"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowLeft, FileQuestion, RefreshCw, Search, Trash2 } from "lucide-react";
import { Alert, Button, Spinner, Tooltip } from "@heroui/react";
import { useStore } from "@/lib/store";
import { useMedia } from "@/hooks/useMedia";
import { ChunkList } from "./ChunkList";
import { MetaGrid } from "./MetaGrid";
import { StatusBadge } from "@/components/sources/StatusBadge";
import { DeleteDialog } from "@/components/sources/DeleteDialog";

type Props = {
  id: string;
  chunkId?: string | undefined;
};

export function DocumentView({ id, chunkId }: Props) {
  const { docs, reindex, removeDoc, loadChunks, mode } = useStore();
  const [query, setQuery] = useState("");
  const [target, setTarget] = useState(false);
  const router = useRouter();
  const narrow = useMedia("(max-width: 640px)");

  const doc = docs.find((item) => item.id === id);

  useEffect(() => {
    if (!doc) return;
    if (mode === "backend" && doc.status === "ready" && doc.chunks.length === 0) {
      void loadChunks(doc, mode);
    }
  }, [doc, mode, loadChunks]);

  const visible = useMemo(() => {
    if (!doc) return [];
    const needle = query.trim().toLowerCase();
    if (!needle) return doc.chunks;
    return doc.chunks.filter(
      (chunk) => chunk.text.toLowerCase().includes(needle) || chunk.section.toLowerCase().includes(needle),
    );
  }, [doc, query]);

  if (!doc) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
        <FileQuestion className="size-8 text-muted" />
        <h1 className="text-[15px] font-medium">Документ недоступен</h1>
        <p className="max-w-md text-[13px] text-muted">
          Источник удалён из базы знаний или относится к другой области. Цитата в диалоге останется, но фрагмент больше
          не открыть.
        </p>
        <Link href="/sources">
          <Button variant="secondary" size="sm">
            <ArrowLeft className="size-3.5" />К базе знаний
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <header className="shrink-0 border-b border-line px-4 py-3 md:px-8">
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/sources"
            className="grid size-8 place-items-center rounded-lg text-muted transition-colors hover:bg-subtle hover:text-ink"
            aria-label="Назад к базе знаний"
          >
            <ArrowLeft className="size-4" />
          </Link>
          <h1 className="min-w-0 truncate text-[15px] font-medium">{doc.name}</h1>
          <StatusBadge status={doc.status} progress={doc.progress} />
          <div className="ml-auto flex items-center gap-1">
            <Tooltip>
              <Tooltip.Trigger>
                <Button
                  variant="ghost"
                  size="sm"
                  isIconOnly
                  aria-label="Переиндексировать"
                  onPress={() => void reindex(doc.id)}
                >
                  <RefreshCw className="size-4" />
                </Button>
              </Tooltip.Trigger>
              <Tooltip.Content>Переиндексировать</Tooltip.Content>
            </Tooltip>
            <Tooltip>
              <Tooltip.Trigger>
                <Button
                  variant="ghost"
                  size="sm"
                  isIconOnly
                  aria-label="Удалить документ"
                  onPress={() => setTarget(true)}
                >
                  <Trash2 className="size-4 text-danger" />
                </Button>
              </Tooltip.Trigger>
              <Tooltip.Content>Удалить</Tooltip.Content>
            </Tooltip>
          </div>
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-8">
        <MetaGrid doc={doc} />

        {doc.status === "processing" || doc.status === "queued" ? (
          <Alert status="warning" className="mt-3">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Title>{doc.stage}</Alert.Title>
              <Alert.Description>
                Документ ещё не полностью доступен поиску: {Math.round(doc.progress)}%
              </Alert.Description>
            </Alert.Content>
            <Spinner size="sm" color="warning" />
          </Alert>
        ) : null}

        {doc.status === "failed" ? (
          <Alert status="danger" className="mt-3">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Title>Индексация не удалась</Alert.Title>
              <Alert.Description>{doc.error ?? "Неизвестная ошибка парсинга"}</Alert.Description>
            </Alert.Content>
            <Button size="sm" variant="secondary" onPress={() => void reindex(doc.id)}>
              Повторить
            </Button>
          </Alert>
        ) : null}

        <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <h2 className="text-sm font-medium">
            Фрагменты <span className="text-muted">({doc.chunks.length})</span>
          </h2>
          <div className="flex h-9 items-center gap-2 rounded-lg border border-line bg-layer-1 px-2.5 focus-within:border-line-strong sm:w-72">
            <Search className="size-4 shrink-0 text-muted" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Поиск по фрагментам"
              aria-label="Поиск по фрагментам"
              className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted"
            />
          </div>
        </div>

        <div className="mt-2">
          <ChunkList chunks={visible} activeId={chunkId} />
        </div>

        {narrow && chunkId ? <p className="pb-4 text-center text-[11px] text-muted">Цитата подсвечена выше</p> : null}
      </div>

      <DeleteDialog
        doc={target ? doc : null}
        onClose={() => setTarget(false)}
        onConfirm={(item) => {
          removeDoc(item.id);
          router.push("/sources");
        }}
      />
    </div>
  );
}
