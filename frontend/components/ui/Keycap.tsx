import type { ReactNode } from "react";

export function Keycap({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-[4px] border border-line bg-layer-1 px-1 font-mono text-[10px] text-ink-secondary">
      {children}
    </span>
  );
}
