import type { Chunk, Doc, SeedEntry, Settings } from "./types";
import { tokens } from "./text";

function sections(text: string): { title: string; body: string }[] {
  const parts = text.split(/^#{1,6}\s+/m).filter(Boolean);
  if (parts.length <= 1) return [{ title: "Документ", body: text }];
  return parts.map((part) => {
    const [first = "", ...rest] = part.split("\n");
    return { title: first.trim(), body: rest.join("\n").trim() };
  });
}

function slice(body: string, size: number, step: number): string[] {
  const text = body.replace(/\s+/g, " ").trim();
  if (text.length <= size) return text ? [text] : [];
  const parts: string[] = [];
  let start = 0;
  while (start < text.length) {
    const end = Math.min(text.length, start + size);
    parts.push(text.slice(start, end).trim());
    if (end === text.length) break;
    start += step;
  }
  return parts;
}

export function split(docId: string, text: string, settings: Settings): Chunk[] {
  const size = settings.chunkSize * 4;
  const step = Math.max(size - settings.overlap * 4, Math.floor(size / 2));
  const sectionsList = sections(text);
  const chunks: Chunk[] = [];

  sectionsList.forEach((section, pageIndex) => {
    slice(section.body, size, step).forEach((body) => {
      chunks.push({
        id: `ch_${docId}_${chunks.length}`,
        docId,
        index: chunks.length,
        page: pageIndex + 1,
        section: section.title,
        text: body,
        tokens: tokens(body),
      });
    });
  });

  return chunks;
}

export function fromSeed(entry: SeedEntry, settings: Settings, index: number): Doc {
  const id = `seed_${index}`;
  const text = entry.sections.map((section) => `## ${section.title}\n${section.text}`).join("\n\n");
  return {
    id,
    name: entry.name,
    kind: entry.kind,
    enterpriseId: entry.enterpriseId,
    size: text.length,
    pages: entry.pages,
    status: "ready",
    progress: 100,
    stage: "Готов",
    chunks: split(id, text, settings),
    addedAt: new Date(Date.UTC(2026, 10, 18 + index, 9, 30)).toISOString(),
  };
}

export function draft(file: File, index: number, enterpriseId: string): Doc {
  const kind = (file.name.split(".").pop() ?? "txt").toLowerCase();
  const allowed = ["pdf", "docx", "md", "txt"];
  return {
    id: `doc_${Date.now().toString(36)}_${index}`,
    name: file.name,
    kind: allowed.includes(kind) ? (kind as Doc["kind"]) : "txt",
    enterpriseId,
    size: file.size,
    pages: 0,
    status: "queued",
    progress: 0,
    stage: "В очереди",
    chunks: [],
    addedAt: new Date().toISOString(),
  };
}
