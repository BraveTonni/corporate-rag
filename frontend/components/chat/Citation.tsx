"use client";

import Link from "next/link";
import { Tooltip } from "@heroui/react";
import { enterpriseShort } from "@/lib/scope";
import type { Cite } from "@/lib/types";
import { Index } from "./Index";

export function Citation({ cite }: { cite: Cite }) {
  return (
    <Tooltip delay={120}>
      <Tooltip.Trigger>
        <Link
          href={`/sources/${cite.docId}?chunk=${cite.chunkId}`}
          aria-label={`Источник ${cite.n}: ${cite.title}, страница ${cite.page}`}
          className="group mx-0.5 inline-flex align-baseline focus-visible:outline-none"
        >
          <Index n={cite.n} className="group-hover:border-accent/60 group-hover:text-accent" />
        </Link>
      </Tooltip.Trigger>
      <Tooltip.Content className="max-w-xs">
        <p className="text-[12px] font-medium">{cite.title}</p>
        <p className="mt-0.5 font-mono text-[10px] text-muted">
          {enterpriseShort(cite.enterpriseId)} · стр. {cite.page} · релевантность {Math.round(cite.score * 100)}%
        </p>
        <p className="mt-1 line-clamp-3 text-[11px] leading-snug">{cite.snippet}</p>
      </Tooltip.Content>
    </Tooltip>
  );
}
