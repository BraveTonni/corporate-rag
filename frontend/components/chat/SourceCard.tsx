"use client";

import Link from "next/link";
import { ArrowUpRight, FileText } from "lucide-react";
import { enterpriseShort } from "@/lib/scope";
import type { Cite } from "@/lib/types";

export function SourceCard({ cite }: { cite: Cite }) {
  return (
    <Link
      href={`/sources/${cite.docId}?chunk=${cite.chunkId}`}
      className="spring-lift block rounded-xl border border-line bg-layer-1 p-3 hover:border-accent/60 hover:bg-layer-2 focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none"
    >
      <div className="flex items-center gap-2">
        <span className="grid size-5 shrink-0 place-items-center rounded-md bg-accent-soft text-[11px] font-semibold text-accent-soft-foreground">
          {cite.n}
        </span>
        <span className="truncate text-[13px] font-medium">{cite.title}</span>
        <ArrowUpRight className="ml-auto size-3.5 shrink-0 text-muted" />
      </div>
      <p className="mt-1 flex items-center gap-1.5 text-[11px] text-muted">
        <FileText className="size-3" />
        {enterpriseShort(cite.enterpriseId)} · стр. {cite.page} · {Math.round(cite.score * 100)}%
      </p>
      <p className="mt-1.5 line-clamp-3 text-[12px] leading-snug text-muted">{cite.snippet}</p>
    </Link>
  );
}
