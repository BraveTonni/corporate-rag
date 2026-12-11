"use client";

import { ListBox, Select } from "@heroui/react";
import { DEFAULT_ENTERPRISE, ENTERPRISES, GROUP } from "@/lib/config";

export function EnterpriseSelect({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <Select
      aria-label="Предприятие"
      value={value}
      onChange={(next) => onChange(String(next ?? DEFAULT_ENTERPRISE))}
      className="w-[200px]"
    >
      <Select.Trigger className="h-9 gap-2 rounded-lg bg-subtle px-2.5 text-sm">
        <Select.Value />
        <Select.Indicator />
      </Select.Trigger>
      <Select.Popover>
        <ListBox>
          {ENTERPRISES.filter((item) => item.id !== GROUP).map((item) => (
            <ListBox.Item key={item.id} id={item.id} textValue={item.name}>
              {item.name}
              <ListBox.ItemIndicator />
            </ListBox.Item>
          ))}
        </ListBox>
      </Select.Popover>
    </Select>
  );
}
