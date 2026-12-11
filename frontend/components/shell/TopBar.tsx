"use client";

import { Button } from "@heroui/react";
import { Menu } from "lucide-react";
import { Mark } from "@/components/brand/Mark";
import { ScopePicker } from "./ScopePicker";
import { ThemeToggle } from "./ThemeToggle";

export function TopBar({ onMenu }: { onMenu: () => void }) {
  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b border-line bg-canvas px-3 md:px-5">
      <Button variant="ghost" isIconOnly aria-label="Открыть меню" className="md:hidden" onPress={onMenu}>
        <Menu className="size-4" />
      </Button>
      <Mark className="size-5 shrink-0 text-accent md:hidden" />
      <div className="ml-auto flex items-center gap-2">
        <ScopePicker />
        <ThemeToggle />
      </div>
    </header>
  );
}
