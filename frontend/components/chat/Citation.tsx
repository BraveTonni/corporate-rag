"use client";

import Link from "next/link";
import { Tooltip } from "@heroui/react";
import { enterpriseShort } from "@/lib/scope";
import type { Cite } from "@/lib/types";

export function Citation({ cite, active }: { cite: Cite; active?: boolean }) {
  return (
    <Tooltip delay={120}>
      <Tooltip.Trigger>
        <Link
          href={`/sources/${cite.docId}?chunk=${cite.chunkId}`}
          aria-label={`Источник ${cite.n}: ${cite.title}, страница ${cite.page}`}
          className={
            active
              ? "mx-0.5 inline-flex h-5 min-w-5 animate-fade items-center justify-center rounded-md bg-accent px-1 align-baseline text-[11px] font-semibold text-accent-foreground"
              : "mx-0.5 inline-flex h-5 min-w-5 animate-fade items-center justify-center rounded-md bg-accent-soft px-1 align-baseline text-[11px] font-semibold text-accent-soft-foreground hover:bg-accent hover:text-accent-foreground"
          }
        >
          {cite.n}
        </Link>
      </Tooltip.Trigger>
      <Tooltip.Content className="max-w-xs">
        <p className="text-[12px] font-medium">{cite.title}</p>
        <p className="mt-0.5 text-[11px] opacity-80">
          {enterpriseShort(cite.enterpriseId)} · стр. {cite.page} · релевантность {Math.round(cite.score * 100)}%
        </p>
        <p className="mt-1 line-clamp-3 text-[11px] leading-snug opacity-90">{cite.snippet}</p>
      </Tooltip.Content>
    </Tooltip>
  );
}
