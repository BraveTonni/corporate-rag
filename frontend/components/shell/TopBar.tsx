"use client";

import { Button } from "@heroui/react";
import { Menu } from "lucide-react";
import { Mark } from "@/components/brand/Mark";
import { ThemeToggle } from "./ThemeToggle";

export function TopBar({ onMenu }: { onMenu: () => void }) {
  return (
    <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line bg-canvas px-3 md:hidden">
      <Button variant="ghost" size="sm" isIconOnly aria-label="Открыть меню" onPress={onMenu}>
        <Menu className="size-4" />
      </Button>
      <div className="flex min-w-0 items-center gap-2">
        <Mark className="size-5 shrink-0 text-accent" />
        <span className="truncate text-sm font-semibold tracking-tight">RAG Studio</span>
      </div>
      <div className="ml-auto">
        <ThemeToggle />
      </div>
    </header>
  );
}
