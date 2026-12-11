import type { Answer, Chunk, Cite, Doc, DocKind, DocStatus, SearchResult } from "../types";
import { tidy, tokens } from "../text";

export type ApiDocumentStatus = "uploaded" | "processing" | "processed" | "failed";

export type ApiDocument = {
  id: number;
  enterprise_id: string;
  title: string;
  source_filename: string;
  status: ApiDocumentStatus;
  chunk_count: number;
  error_message?: string | null;
  created_at: string;
  updated_at: string;
};

export type ApiChunk = {
  id: number;
  chunk_index: number;
  page?: number | null;
  section?: string | null;
  content: string;
  created_at: string;
};

export type ApiSource = {
  enterprise_id: string;
  document_id: number;
  document_title: string;
  chunk_index: number;
  page?: number | null;
  score: number;
  excerpt: string;
};

export type ApiSearchResult = Omit<ApiSource, "excerpt"> & {
  chunk_id: number;
  section?: string | null;
  content: string;
};

export type ApiAnswer = {
  enterprise_id: string;
  question: string;
  answer: string;
  insufficient: boolean;
  model?: string | null;
  documents_used: number;
  retrieved_chunks: number;
  sources: ApiSource[];
};

export type ApiSearchResponse = {
  enterprise_id: string;
  query: string;
  total: number;
  documents_used: number;
  results: ApiSearchResult[];
};

export type ApiEnterprise = {
  id: string;
  document_count: number;
  chunk_count: number;
  processed_documents: number;
  last_updated_at?: string | null;
};

const KIND: Record<string, DocKind> = {
  pdf: "pdf",
  docx: "docx",
  md: "md",
  markdown: "md",
  txt: "txt",
};

const STATUS: Record<ApiDocumentStatus, DocStatus> = {
  uploaded: "queued",
  processing: "processing",
  processed: "ready",
  failed: "failed",
};

const STAGE: Record<DocStatus, string> = {
  queued: "В очереди",
  processing: "Индексация",
  ready: "Готов",
  failed: "Ошибка",
  stale: "Устарел",
};

const PROGRESS: Record<DocStatus, number> = {
  queued: 10,
  processing: 55,
  ready: 100,
  failed: 0,
  stale: 0,
};

export function docId(enterpriseId: string, id: number): string {
  return `be:${enterpriseId}:${id}`;
}

export function parseDocId(value: string): { enterpriseId: string; id: number } {
  const match = /^be:([A-Za-z0-9][A-Za-z0-9_-]*):(\d+)$/.exec(value);
  if (!match?.[1] || !match[2]) throw new Error(`Некорректный идентификатор документа: ${value}`);
  return { enterpriseId: match[1], id: Number(match[2]) };
}

export function kindOf(filename: string): DocKind {
  const ext = filename.split(".").pop()?.toLowerCase() ?? "";
  return KIND[ext] ?? "txt";
}

export function toDoc(item: ApiDocument): Doc {
  const status = STATUS[item.status];
  return {
    id: docId(item.enterprise_id, item.id),
    name: item.title,
    kind: kindOf(item.source_filename),
    enterpriseId: item.enterprise_id,
    size: 0,
    pages: Math.max(1, item.chunk_count),
    status,
    progress: PROGRESS[status],
    stage: STAGE[status],
    chunks: [],
    addedAt: item.created_at,
    error: item.error_message ?? undefined,
  };
}

function cite(source: ApiSource, snippet: string, n: number, fallbackEnterprise: string, max: number): Cite {
  const enterpriseId = source.enterprise_id || fallbackEnterprise;
  return {
    n,
    chunkId: `be:${enterpriseId}:${source.document_id}:${source.chunk_index}`,
    docId: docId(enterpriseId, source.document_id),
    enterpriseId,
    title: source.document_title,
    page: source.page ?? 1,
    snippet: tidy(snippet),
    score: max > 0 ? source.score / max : 0,
  };
}

export function toCites(sources: ApiSource[], fallbackEnterprise: string): { cites: Cite[]; maxScore: number } {
  const max = Math.max(0, ...sources.map((source) => source.score));
  return {
    cites: sources.map((source, index) => cite(source, source.excerpt, index + 1, fallbackEnterprise, max)),
    maxScore: max,
  };
}

export function toAnswer(response: ApiAnswer, fallbackEnterprise: string): Answer {
  const { cites, maxScore } = toCites(response.sources, fallbackEnterprise);
  return {
    text: response.answer,
    cites,
    abstained: response.insufficient,
    reason: response.insufficient ? "Модель считает контекст недостаточным" : undefined,
    maxScore,
  };
}

export function toSearchResult(results: ApiSearchResult[], fallbackEnterprise: string): SearchResult {
  const max = Math.max(0, ...results.map((result) => result.score));
  const sources: ApiSource[] = results.map((result) => ({
    enterprise_id: result.enterprise_id,
    document_id: result.document_id,
    document_title: result.document_title,
    chunk_index: result.chunk_index,
    page: result.page ?? null,
    score: result.score,
    excerpt: result.content,
  }));
  return {
    hits: sources.map((source, index) => cite(source, source.excerpt, index + 1, fallbackEnterprise, max)),
    nearMiss: [],
    maxScore: max,
  };
}

export function toChunk(item: ApiChunk, documentId: string): Chunk {
  return {
    id: `${documentId}:${item.chunk_index}`,
    docId: documentId,
    index: item.chunk_index,
    page: item.page ?? 1,
    section: item.section ?? "Документ",
    text: item.content,
    tokens: tokens(item.content),
  };
}
