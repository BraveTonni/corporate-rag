import type {
  AskResponse as ApiAnswer,
  AskSource as ApiSource,
  Document as ApiDoc,
  SearchResult as ApiHit,
} from "./generated/types.gen";
import type { Answer, Cite, Doc, DocKind, DocStatus, SearchResult } from "../types";

type Hit = {
  document_id: number;
  document_title: string;
  chunk_index: number;
  page?: number | null;
  score: number;
};

const KIND: Record<string, DocKind> = { pdf: "pdf", docx: "docx", md: "md", markdown: "md", txt: "txt" };

const STATUS: Record<ApiDoc["status"], DocStatus> = {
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

export function docId(enterpriseId: string, id: number): string {
  return `be:${enterpriseId}:${id}`;
}

export function parseDocId(value: string): { enterpriseId: string; id: number } {
  const match = /^be:([^:]+):(\d+)$/.exec(value);
  if (!match?.[1] || !match[2]) throw new Error(`Некорректный идентификатор документа: ${value}`);
  return { enterpriseId: match[1], id: Number(match[2]) };
}

function kindOf(filename: string): DocKind {
  const ext = filename.split(".").pop()?.toLowerCase() ?? "";
  return KIND[ext] ?? "txt";
}

function cite(source: Hit, snippet: string, n: number, enterpriseId: string, max: number): Cite {
  return {
    n,
    chunkId: `be:${source.document_id}:${source.chunk_index}`,
    docId: docId(enterpriseId, source.document_id),
    enterpriseId,
    title: source.document_title,
    page: source.page ?? 1,
    snippet,
    score: max > 0 ? source.score / max : 0,
  };
}

export function toDoc(item: ApiDoc): Doc {
  const status = STATUS[item.status];
  return {
    id: docId(item.enterprise_id, item.id),
    name: item.title,
    kind: kindOf(item.source_filename),
    enterpriseId: item.enterprise_id,
    size: 0,
    pages: Math.max(1, item.chunk_count),
    status,
    progress: status === "ready" ? 100 : 0,
    stage: STAGE[status],
    chunks: [],
    addedAt: item.created_at,
    error: item.error_message ?? undefined,
  };
}

export function toCites(sources: ApiSource[], enterpriseId: string): { cites: Cite[]; maxScore: number } {
  const max = Math.max(0, ...sources.map((source) => source.score));
  return {
    cites: sources.map((source, index) => cite(source, source.excerpt, index + 1, enterpriseId, max)),
    maxScore: max,
  };
}

export function toAnswer(response: ApiAnswer, enterpriseId: string): Answer {
  const { cites, maxScore } = toCites(response.sources, enterpriseId);
  return {
    text: response.answer,
    cites,
    abstained: response.insufficient,
    reason: response.insufficient ? "Модель считает контекст недостаточным" : undefined,
    maxScore,
  };
}

export function toSearchResult(results: ApiHit[], enterpriseId: string): SearchResult {
  const max = Math.max(0, ...results.map((result) => result.score));
  return {
    hits: results.map((result, index) => cite(result, result.content, index + 1, enterpriseId, max)),
    nearMiss: [],
    maxScore: max,
  };
}
