"use client";

import { Sparkles } from "lucide-react";
import { scopeLabel } from "@/lib/scope";
import { suggestions } from "@/lib/suggest";
import { useStore } from "@/lib/store";

export function EmptyChat({ onAsk }: { onAsk: (question: string) => void }) {
  const { scope, docs } = useStore();
  const ready = docs.filter((doc) => doc.status === "ready").length;

  return (
    <div className="animate-fade mx-auto flex w-full max-w-2xl flex-col items-center px-4 py-10 text-center md:py-16">
      <div className="grid size-12 place-items-center rounded-2xl bg-accent-soft text-accent-soft-foreground">
        <Sparkles className="size-6" />
      </div>
      <h1 className="mt-4 text-xl font-semibold">Спросите свои документы</h1>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-muted">
        Ответы строятся только по базе знаний «{scopeLabel(scope)}»: {ready} документов проиндексировано. Каждое утверждение
        подкреплено ссылкой на фрагмент.
      </p>
      <div className="mt-6 grid w-full gap-2 sm:grid-cols-2">
        {suggestions(scope).map((question) => (
          <button
            key={question}
            onClick={() => onAsk(question)}
            className="rounded-xl border border-line bg-layer-1 p-3 text-left text-[13px] leading-snug transition-colors hover:border-accent/50 hover:bg-layer-2 focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none"
          >
            {question}
          </button>
        ))}
      </div>
    </div>
  );
}
