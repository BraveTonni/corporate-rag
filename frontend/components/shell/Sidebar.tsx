"use client";

import Link from "next/link";
import { Button, ScrollShadow, Separator, cn } from "@heroui/react";
import { Database, MessageSquare, Plus, Settings, Trash2 } from "lucide-react";
import { useStore } from "@/lib/store";
import { plural } from "@/lib/format";
import { Mark } from "@/components/brand/Mark";
import { NavItem } from "./NavItem";
import { ScopePicker } from "./ScopePicker";
import { ThemeToggle } from "./ThemeToggle";

type Props = {
  onNavigate?: () => void;
};

export function Sidebar({ onNavigate }: Props) {
  const { threads, activeId, docs, newThread, openThread, removeThread, clearHistory } = useStore();
  const ready = docs.filter((doc) => doc.status === "ready").length;

  return (
    <div className="flex h-full flex-col">
      <div className="shrink-0 px-3 pt-3">
        <div className="flex h-8 items-center justify-between gap-2 px-1">
          <Link
            href="/"
            onClick={() => onNavigate?.()}
            className="flex min-w-0 items-center gap-2 rounded-md focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none"
          >
            <Mark className="size-6 shrink-0 text-accent" />
            <span className="truncate text-sm font-semibold tracking-tight">RAG Studio</span>
          </Link>
          <div className="hidden md:block">
            <ThemeToggle />
          </div>
        </div>

        <div className="mt-3">
          <ScopePicker />
        </div>

        <Button
          variant="secondary"
          size="sm"
          fullWidth
          className="press mt-2 justify-start"
          onPress={() => {
            newThread();
            onNavigate?.();
          }}
        >
          <Plus className="size-4" />
          Новый чат
        </Button>
      </div>

      <nav className="mt-4 flex flex-col gap-0.5 px-2">
        <NavItem href="/" label="Чат" icon={MessageSquare} onNavigate={onNavigate} />
        <NavItem href="/sources" label="База знаний" icon={Database} onNavigate={onNavigate} />
        <NavItem href="/settings" label="Настройки" icon={Settings} onNavigate={onNavigate} />
      </nav>

      <Separator className="my-3" />

      <div className="flex items-center justify-between px-4 pb-1">
        <span className="text-[11px] text-muted">История</span>
        {threads.length ? (
          <button
            type="button"
            onClick={clearHistory}
            className="text-[11px] text-muted transition-colors hover:text-danger focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none"
          >
            Очистить
          </button>
        ) : null}
      </div>

      <ScrollShadow className="min-h-0 flex-1 px-2" hideScrollBar>
        {threads.length ? (
          <div className="flex flex-col gap-0.5 pb-2">
            {threads.map((thread) => (
              <div
                key={thread.id}
                className={cn(
                  "group flex items-center rounded-lg",
                  thread.id === activeId ? "bg-subtle" : "hover:bg-subtle",
                )}
              >
                <button
                  type="button"
                  onClick={() => {
                    openThread(thread.id);
                    onNavigate?.();
                  }}
                  className="min-w-0 flex-1 truncate px-2.5 py-2 text-left text-[13px] focus-visible:outline-none"
                >
                  {thread.title}
                </button>
                <button
                  type="button"
                  aria-label="Удалить диалог"
                  onClick={() => removeThread(thread.id)}
                  className="mr-1 grid size-6 shrink-0 place-items-center rounded text-muted opacity-0 transition-opacity group-hover:opacity-100 hover:text-danger focus-visible:opacity-100"
                >
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <p className="px-2.5 py-2 text-[12px] leading-relaxed text-muted">Диалоги появятся после первого вопроса.</p>
        )}
      </ScrollShadow>

      <div className="shrink-0 border-t border-line px-4 py-3">
        <div className="flex items-center justify-between font-mono text-[10px] text-muted tabular-nums">
          <span>
            {ready} / {docs.length} документов
          </span>
          <span>{plural(threads.length, "диалог", "диалога", "диалогов")}</span>
        </div>
      </div>
    </div>
  );
}
