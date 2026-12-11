"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { enterpriseShort } from "@/lib/scope";
import type { Cite } from "@/lib/types";
import { Index } from "./Index";

export function SourceCard({ cite, order }: { cite: Cite; order: number }) {
  return (
    <li className="animate-rise" style={{ animationDelay: `${Math.min(order, 5) * 40}ms` }}>
      <Link
        href={`/sources/${cite.docId}?chunk=${cite.chunkId}`}
        className="group flex gap-3 py-3 focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none"
      >
        <Index n={cite.n} className="group-hover:border-accent/60 group-hover:text-accent" />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <span className="truncate text-[13px] font-medium">{cite.title}</span>
            <ArrowUpRight className="ml-auto size-3.5 shrink-0 text-muted opacity-0 transition-opacity group-hover:opacity-100" />
          </div>
          <p className="mt-0.5 font-mono text-[10px] text-muted">
            {enterpriseShort(cite.enterpriseId)} · стр. {cite.page} · {Math.round(cite.score * 100)}%
          </p>
          <p className="mt-1 line-clamp-2 text-[12px] leading-snug text-ink-muted">{cite.snippet}</p>
        </div>
      </Link>
    </li>
  );
}
