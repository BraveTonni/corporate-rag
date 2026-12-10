"use client";

import { Slider } from "@heroui/react";

type Props = {
  label: string;
  hint?: string;
  value: number;
  min: number;
  max: number;
  step: number;
  format: (value: number) => string;
  onChange: (value: number) => void;
};

export function ParamSlider({ label, hint, value, min, max, step, format, onChange }: Props) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-3">
        <span className="text-[13px] font-medium">{label}</span>
        <span className="rounded-md bg-subtle px-1.5 py-0.5 text-[12px] tabular-nums">{format(value)}</span>
      </div>
      <Slider
        aria-label={label}
        value={value}
        minValue={min}
        maxValue={max}
        step={step}
        onChange={(next) => {
          const picked = Array.isArray(next) ? next[0] : next;
          if (typeof picked === "number") onChange(picked);
        }}
      >
        <Slider.Track>
          <Slider.Fill />
          <Slider.Thumb />
        </Slider.Track>
      </Slider>
      {hint ? <p className="text-[11px] text-muted">{hint}</p> : null}
    </div>
  );
}
