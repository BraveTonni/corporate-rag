"use client";

import type { ReactNode } from "react";
import { Toast } from "@heroui/react";
import { StoreProvider } from "@/lib/store";
import { AppShell } from "@/components/shell/AppShell";

export function Providers({ children }: { children: ReactNode }) {
  return (
    <StoreProvider>
      <AppShell>{children}</AppShell>
      <Toast.Provider placement="bottom end" />
    </StoreProvider>
  );
}
