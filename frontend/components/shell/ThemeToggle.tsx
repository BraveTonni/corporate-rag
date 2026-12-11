"use client";

import { useEffect, useState } from "react";
import { Button, Tooltip } from "@heroui/react";
import { Monitor, Moon, Sun } from "lucide-react";
import { useStore } from "@/lib/store";

const ORDER = ["light", "dark", "system"] as const;
const LABEL = { light: "Светлая тема", dark: "Тёмная тема", system: "Как в системе" } as const;

export function ThemeToggle() {
  const { theme, setTheme } = useStore();
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  const current = mounted ? theme : "dark";
  const Icon = current === "light" ? Sun : current === "system" ? Monitor : Moon;

  const cycle = () => {
    setTheme(ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length]);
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
