"use client";

import { useSyncExternalStore } from "react";

const subscribe = () => () => {};
const client = () => true;
const server = () => false;

export function useHydrated(): boolean {
  return useSyncExternalStore(subscribe, client, server);
}
