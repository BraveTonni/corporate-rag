import type { Doc } from "./types";
import { ENTERPRISES, GROUP } from "./config";

export function enterpriseName(id: string): string {
  return ENTERPRISES.find((item) => item.id === id)?.name ?? "Группа компаний";
}

export function enterpriseShort(id: string): string {
  return ENTERPRISES.find((item) => item.id === id)?.short ?? "Группа";
}

export function scopeLabel(scope: string): string {
  return scope === GROUP ? "Группа компаний" : enterpriseName(scope);
}

export function inScope(docs: Doc[], scope: string): Doc[] {
  if (scope === GROUP) return docs;
  return docs.filter((doc) => doc.enterpriseId === scope);
}

export function countByEnterprise(docs: Doc[]): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const enterprise of ENTERPRISES) {
    counts[enterprise.id] = docs.filter((doc) => doc.enterpriseId === enterprise.id).length;
  }
  return counts;
}
