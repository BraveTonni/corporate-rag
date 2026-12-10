import { CORPUS } from "./corpus";
import { fromSeed } from "./chunks";
import { DEFAULT_SETTINGS } from "./config";
import type { Doc, Settings } from "./types";

export function seedDocs(settings: Settings = DEFAULT_SETTINGS): Doc[] {
  return CORPUS.map((entry, index) => fromSeed(entry, settings, index));
}

export function seedRaw(id: string): string | undefined {
  const entry = CORPUS[Number(id.replace("seed_", ""))];
  if (!entry) return undefined;
  return entry.sections.map((section) => `## ${section.title}\n${section.text}`).join("\n\n");
}

export function isSeed(id: string): boolean {
  return id.startsWith("seed_");
}
