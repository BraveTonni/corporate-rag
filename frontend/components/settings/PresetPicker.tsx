"use client";

import { cn } from "@heroui/react";
import { PRESETS } from "@/lib/config";
import type { Settings } from "@/lib/types";

type Key = keyof typeof PRESETS;

function match(settings: Settings): Key | null {
  for (const key of Object.keys(PRESETS) as Key[]) {
    const preset = PRESETS[key];
    if (settings.topK === preset.topK && settings.threshold === preset.threshold && settings.rerank === preset.rerank) {
      return key;
    }
  }
  return null;
}

export function PresetPicker({
  settings,
  onApply,
}: {
  settings: Settings;
  onApply: (settings: Pick<Settings, "topK" | "threshold" | "rerank">) => void;
}) {
  const current = match(settings);

  return (
    <div className="flex flex-col gap-2">
      <div className="grid gap-2 sm:grid-cols-3">
        {(Object.keys(PRESETS) as Key[]).map((key) => {
          const preset = PRESETS[key];
          const active = current === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => onApply({ topK: preset.topK, threshold: preset.threshold, rerank: preset.rerank })}
              aria-pressed={active}
              className={cn(
                "rounded-xl border px-3 py-2 text-left transition-colors focus-visible:ring-2 focus-visible:ring-focus focus-visible:outline-none",
                active
                  ? "border-line-strong bg-layer-2"
                  : "border-line bg-layer-1 hover:border-line-strong hover:bg-layer-2",
              )}
            >
              <span className="block text-[13px] font-medium">{preset.label}</span>
              <span className="block font-mono text-[10px] text-muted">
                top-K {preset.topK} · порог {preset.threshold.toFixed(2)}
                {preset.rerank ? " · rerank" : ""}
              </span>
            </button>
          );
        })}
      </div>
      <p className="text-[11px] text-muted">
        {current ? `Выбран пресет «${PRESETS[current].label}»` : "Настройки изменены вручную — пресет не выбран"}
      </p>
    </div>
  );
}
