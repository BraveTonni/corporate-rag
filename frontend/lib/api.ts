import type { Answer, Doc, Settings } from "./types";
import { compose } from "./answer";
import { build, search } from "./search";
import { draft, split } from "./chunks";
import { stream } from "./stages";

export const ACCEPTED = ["md", "markdown", "txt", "csv", "json"];

export function accepted(file: File): boolean {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  return ACCEPTED.includes(ext);
}

export async function read(file: File): Promise<string> {
  if (!accepted(file)) {
    throw new Error("В демо-режиме поддерживаются только .md и .txt: PDF и DOCX требуют серверного парсера");
  }
  const text = await file.text();
  if (!text.trim()) {
    throw new Error("В файле не найден текст");
  }
  return text;
}

export function query(docs: Doc[], question: string, settings: Settings): Answer {
  return compose(question, search(build(docs), question, settings), settings);
}

export function index(doc: Doc, text: string, settings: Settings): Doc {
  return {
    ...doc,
    chunks: split(doc.id, text, settings),
    pages: Math.max(1, Math.ceil(text.length / 1800)),
    status: "ready",
    progress: 100,
    stage: "Готов",
    raw: text,
    error: undefined,
  };
}

export function failed(file: File, error: string, total: number, enterpriseId: string): Doc {
  return { ...draft(file, total, enterpriseId), status: "failed", stage: "Ошибка", error };
}

export { draft, stream };
