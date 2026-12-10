"use client";

import { memo, useMemo, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Cite } from "@/lib/types";
import { Citation } from "./Citation";

type Part = { kind: "text"; value: string } | { kind: "cite"; value: number };

const inline: Components = {
  p: ({ children }) => <>{children}</>,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer" className="text-accent underline underline-offset-2">
      {children}
    </a>
  ),
};

function parse(text: string): Part[] {
  const parts: Part[] = [];
  let last = 0;
  for (const match of text.matchAll(/\[(\d+)\]/g)) {
    const at = match.index ?? 0;
    if (at > last) parts.push({ kind: "text", value: text.slice(last, at) });
    parts.push({ kind: "cite", value: Number(match[1]) });
    last = at + match[0].length;
  }
  if (last < text.length) parts.push({ kind: "text", value: text.slice(last) });
  return parts;
}

function Segments({ text, cites }: { text: string; cites: Cite[] }) {
  const parts = useMemo(() => parse(text), [text]);

  return (
    <>
      {parts.map((part, index): ReactNode => {
        if (part.kind === "text") {
          return (
            <ReactMarkdown key={index} remarkPlugins={[remarkGfm]} components={inline}>
              {part.value}
            </ReactMarkdown>
          );
        }
        const cite = cites.find((item) => item.n === part.value);
        if (!cite) return <span key={index}>[{part.value}]</span>;
        return <Citation key={index} cite={cite} />;
      })}
    </>
  );
}

type Props = {
  text: string;
  cites: Cite[];
  streaming?: boolean;
};

export const Answer = memo(function Answer({ text, cites, streaming }: Props) {
  return (
    <div className="chat-md">
      <Segments text={text} cites={cites} />
      {streaming ? <span className="caret ml-0.5 inline-block h-[1em] w-[2px] translate-y-[2px] bg-accent" /> : null}
    </div>
  );
});
