"use client";

import { ListBox, Select } from "@heroui/react";
import { Building2 } from "lucide-react";
import { ENTERPRISES } from "@/lib/config";
import { useStore } from "@/lib/store";

export function ScopePicker() {
  const { scope, setScope } = useStore();

  return (
    <Select
      aria-label="Область данных"
      value={scope}
      onChange={(value) => setScope(String(value ?? "group"))}
      className="w-full"
    >
      <Select.Trigger className="h-9 w-full justify-start gap-2 overflow-hidden rounded-lg border-transparent bg-subtle px-2.5 text-[13px] whitespace-nowrap hover:bg-subtle-hover">
        <Building2 className="size-4 shrink-0 text-muted" />
        <Select.Value className="truncate text-left" />
        <Select.Indicator />
      </Select.Trigger>
      <Select.Popover>
        <ListBox>
          {ENTERPRISES.map((item) => (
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
