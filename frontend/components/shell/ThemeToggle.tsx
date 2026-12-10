"use client";

import { Button, Tooltip } from "@heroui/react";
import { Monitor, Moon, Sun } from "lucide-react";
import { useHydrated } from "@/hooks/useHydrated";
import { useStore } from "@/lib/store";

const ORDER = ["light", "dark", "system"] as const;
const LABEL = { light: "Светлая тема", dark: "Тёмная тема", system: "Как в системе" } as const;

export function ThemeToggle() {
  const { theme, setTheme } = useStore();
  const hydrated = useHydrated();

  const current = hydrated ? theme : "dark";
  const Icon = current === "light" ? Sun : current === "system" ? Monitor : Moon;

  const cycle = () => {
    setTheme(ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length] ?? "dark");
  };

  return (
    <Tooltip>
      <Tooltip.Trigger>
        <Button variant="ghost" isIconOnly aria-label={LABEL[current]} onPress={cycle}>
          <Icon className="size-4" />
        </Button>
      </Tooltip.Trigger>
      <Tooltip.Content>{LABEL[current]}</Tooltip.Content>
    </Tooltip>
  );
}
