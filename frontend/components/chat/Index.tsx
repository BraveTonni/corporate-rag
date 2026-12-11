import { cn } from "@heroui/react";

type Props = {
  n: number;
  className?: string | undefined;
};

export function Index({ n, className }: Props) {
  return (
    <span
      className={cn(
        "inline-flex h-5 min-w-5 items-center justify-center rounded-[5px] border border-line px-1 font-mono text-[10px] text-ink-secondary tabular-nums transition-colors",
        className,
      )}
    >
      {n}
    </span>
  );
}
