"use client";

import type { ReactNode } from "react";
import { Drawer, useOverlayState } from "@heroui/react";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";

export function AppShell({ children }: { children: ReactNode }) {
  const nav = useOverlayState();

  return (
    <div className="flex h-dvh overflow-hidden">
      <aside className="hidden w-[264px] shrink-0 border-r border-line bg-layer-1 md:block">
        <Sidebar />
      </aside>

      <Drawer state={nav}>
        <Drawer.Backdrop>
          <Drawer.Content placement="left" className="w-[280px] bg-layer-1">
            <Drawer.Dialog>
              <Drawer.CloseTrigger />
              <Drawer.Body className="p-0">
                <Sidebar onNavigate={nav.close} />
              </Drawer.Body>
            </Drawer.Dialog>
          </Drawer.Content>
        </Drawer.Backdrop>
      </Drawer>

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onMenu={nav.open} />
        <main className="min-h-0 flex-1 overflow-hidden">{children}</main>
      </div>
    </div>
  );
}
