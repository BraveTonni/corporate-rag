"use client";

import { ArrowUpRight } from "lucide-react";
import { Mark } from "@/components/brand/Mark";
import { scopeLabel } from "@/lib/scope";
import { suggestions } from "@/lib/suggest";
import { useStore } from "@/lib/store";

export function EmptyChat({ onAsk }: { onAsk: (question: string) => void }) {
  const { scope, docs } = useStore();
  const ready = docs.filter((doc) => doc.status === "ready").length;

  return (
    <div className="mx-auto flex min-h-full w-full max-w-xl animate-fade flex-col justify-center px-4 py-14">
      <Mark className="size-8 text-accent" />
      <h1 className="mt-5 text-[22px] font-medium tracking-tight">Задайте вопрос по документам</h1>
      <p className="mt-2 text-sm leading-relaxed text-ink-muted">
        Ответ строится только по базе знаний «{scopeLabel(scope)}»: {ready} документов проиндексировано. Каждое
        утверждение подкреплено ссылкой на фрагмент.
      </p>
      <div className="mt-8 border-t border-line">
        {suggestions(scope).map((question, index) => (
          <button
            key={question}
            type="button"
            onClick={() => onAsk(question)}
            style={{ animationDelay: `${index * 40}ms` }}
            className="group flex w-full animate-rise items-center gap-3 border-b border-line py-3 text-left text-[13px] text-ink-secondary transition-colors hover:text-ink focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none"
          >
            <span className="font-mono text-[10px] text-muted tabular-nums">{String(index + 1).padStart(2, "0")}</span>
            <span className="min-w-0 flex-1">{question}</span>
            <ArrowUpRight className="size-3.5 shrink-0 text-muted opacity-0 transition-opacity group-hover:opacity-100" />
          </button>
        ))}
      </div>
    </div>
  );
}
