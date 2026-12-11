"use client";

import { ListBox, Select, cn } from "@heroui/react";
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
      className="w-[200px] sm:w-[220px] md:w-[240px]"
    >
      <Select.Trigger className={cn("h-9 gap-2 overflow-hidden rounded-lg bg-subtle px-2.5 text-sm whitespace-nowrap")}>
        <Building2 className="size-4 shrink-0 text-muted" />
        <Select.Value className="truncate" />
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
