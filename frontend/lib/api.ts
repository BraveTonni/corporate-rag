import type { Answer, Doc, Settings } from "./types";
import { compose } from "./answer";
import { build, search } from "./search";
import { draft, split } from "./chunks";
import { stream } from "./stages";

export { ApiError } from "./backend";
export {
  ask as askRemote,
  askStream,
  chunks as chunksRemote,
  document as documentRemote,
  documents as documentsRemote,
  enterprises as enterprisesRemote,
  health as healthRemote,
  processDocument,
  removeDocument,
  reprocessDocument,
  search as searchRemote,
  upload as uploadRemote,
} from "./backend";

const MOCK_ACCEPTED = ["md", "markdown", "txt"];
const BACKEND_ACCEPTED = ["md", "markdown", "txt", "html", "htm", "pdf", "docx", "xlsx", "pptx"];

export const ACCEPTED = BACKEND_ACCEPTED;

export function accepted(file: File, mode: "backend" | "mock" = "mock"): boolean {
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  return (mode === "backend" ? BACKEND_ACCEPTED : MOCK_ACCEPTED).includes(ext);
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
  return compose(question, search(build(docs), question, settings));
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
