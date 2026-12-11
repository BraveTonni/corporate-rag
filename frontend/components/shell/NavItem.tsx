"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { LucideIcon } from "lucide-react";
import { cn } from "@heroui/react";

type Props = {
  href: string;
  label: string;
  icon: LucideIcon;
  onNavigate?: (() => void) | undefined;
};

export function NavItem({ href, label, icon: Icon, onNavigate }: Props) {
  const path = usePathname();
  const active = href === "/" ? path === "/" : path.startsWith(href);

  return (
    <Link
      href={href}
      {...(onNavigate ? { onClick: onNavigate } : {})}
      aria-current={active ? "page" : false}
      className={cn(
        "flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors",
        "focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none",
        active ? "bg-accent-soft font-medium text-accent-soft-foreground" : "text-muted hover:bg-subtle hover:text-ink",
      )}
    >
      <Icon className="size-4 shrink-0" />
      <span className="truncate">{label}</span>
    </Link>
  );
}
