import { API_URL, GROUP } from "./config";
import type { Answer, Capabilities, Chunk, Cite, Doc, MessageMeta, Phase, SearchResult } from "./types";
import {
  docId,
  parseDocId,
  toAnswer,
  toChunk,
  toCites,
  toDoc,
  toSearchResult,
  type ApiAnswer,
  type ApiChunk,
  type ApiDocument,
  type ApiEnterprise,
  type ApiSearchResponse,
  type ApiSource,
} from "./sdk/mapping";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;

  constructor(status: number, code: string | null, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export type RemoteEvent =
  | { type: "phase"; phase: Phase }
  | { type: "sources"; cites: Cite[] }
  | { type: "token"; delta: string }
  | { type: "done"; meta: MessageMeta; insufficient: boolean };

type ErrorBody = { detail?: unknown; code?: unknown };

function scopeOf(scope: string): string {
  return scope === GROUP ? GROUP : scope;
}

function basePath(scope: string): string {
  return `/api/v1/enterprises/${encodeURIComponent(scopeOf(scope))}/knowledge`;
}

async function errorFrom(response: Response): Promise<ApiError> {
  let body: ErrorBody | null = null;
  try {
    body = (await response.json()) as ErrorBody;
  } catch {
    body = null;
  }
  const detail = body?.detail;
  const message =
    typeof detail === "string"
      ? detail
      : Array.isArray(detail)
        ? "Некорректный запрос"
        : `Ошибка сервиса (${response.status})`;
  const code = typeof body?.code === "string" ? body.code : null;
  return new ApiError(response.status, code, message);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { Accept: "application/json", ...(init?.headers ?? {}) },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, null, "Бэкенд недоступен");
  }
  if (!response.ok) throw await errorFrom(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function health(): Promise<Capabilities> {
  return request<Capabilities>("/health");
}

export async function enterprises(): Promise<ApiEnterprise[]> {
  const data = await request<{ items: ApiEnterprise[] }>("/api/v1/enterprises");
  return data.items;
}

export async function documents(scope: string): Promise<Doc[]> {
  const items: ApiDocument[] = [];
  let offset = 0;
  for (;;) {
    const page = await request<{ items: ApiDocument[]; total: number }>(
      `${basePath(scope)}/documents?offset=${offset}&limit=100`,
    );
    items.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0 || offset >= page.total) break;
  }
  return items.map(toDoc);
}

export async function document(doc: Doc): Promise<Doc> {
  const { enterpriseId, id } = parseDocId(doc.id);
  const data = await request<ApiDocument>(
    `/api/v1/enterprises/${encodeURIComponent(enterpriseId)}/knowledge/documents/${id}`,
  );
  return toDoc(data);
}

export async function chunks(doc: Doc): Promise<Chunk[]> {
  const { enterpriseId, id } = parseDocId(doc.id);
  const items: ApiChunk[] = [];
  let offset = 0;
  for (;;) {
    const page = await request<{ items: ApiChunk[]; total: number }>(
      `/api/v1/enterprises/${encodeURIComponent(enterpriseId)}/knowledge/documents/${id}/chunks?offset=${offset}&limit=100`,
    );
    items.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0 || offset >= page.total) break;
  }
  return items.map((item) => toChunk(item, doc.id));
}

export async function ask(scope: string, question: string, topK?: number): Promise<Answer> {
  const data = await request<ApiAnswer>(`${basePath(scope)}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, ...(topK === undefined ? {} : { top_k: topK }) }),
  });
  return toAnswer(data, scopeOf(scope));
}

export async function search(scope: string, query: string, topK?: number): Promise<SearchResult> {
  const data = await request<ApiSearchResponse>(`${basePath(scope)}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, ...(topK === undefined ? {} : { top_k: topK }) }),
  });
  return toSearchResult(data.results, scopeOf(scope));
}

export async function upload(scope: string, file: File, title?: string): Promise<Doc> {
  const body = new FormData();
  body.append("file", file);
  body.append("title", title ?? file.name.replace(/\.[^.]+$/, ""));
  const data = await request<{ document: ApiDocument }>(`${basePath(scope)}/documents`, {
    method: "POST",
    body,
  });
  return toDoc(data.document);
}

export async function processDocument(doc: Doc): Promise<Doc> {
  const { enterpriseId, id } = parseDocId(doc.id);
  const data = await request<ApiDocument>(
    `/api/v1/enterprises/${encodeURIComponent(enterpriseId)}/knowledge/documents/${id}/process`,
    { method: "POST" },
  );
  return toDoc(data);
}

export async function reprocessDocument(doc: Doc): Promise<Doc> {
  const { enterpriseId, id } = parseDocId(doc.id);
  const data = await request<ApiDocument>(
    `/api/v1/enterprises/${encodeURIComponent(enterpriseId)}/knowledge/documents/${id}/reprocess`,
    { method: "POST" },
  );
  return toDoc(data);
}

export async function removeDocument(doc: Doc): Promise<void> {
  const { enterpriseId, id } = parseDocId(doc.id);
  await request<void>(`/api/v1/enterprises/${encodeURIComponent(enterpriseId)}/knowledge/documents/${id}`, {
    method: "DELETE",
  });
}

type SseFrame = { event: string; data: string };

function parseFrames(buffer: string, flush = false): { frames: SseFrame[]; rest: string } {
  const frames: SseFrame[] = [];
  let rest = buffer.replace(/\r\n/g, "\n");
  for (;;) {
    const index = rest.indexOf("\n\n");
    if (index < 0) break;
    const raw = rest.slice(0, index);
    rest = rest.slice(index + 2);
    const event = /^event:\s*(.+)$/m.exec(raw)?.[1]?.trim() ?? "message";
    const data = raw
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trim())
      .join("\n");
    if (data) frames.push({ event, data });
  }
  if (flush && rest.trim()) {
    const event = /^event:\s*(.+)$/m.exec(rest)?.[1]?.trim() ?? "message";
    const data = rest
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trim())
      .join("\n");
    if (data) frames.push({ event, data });
    rest = "";
  }
  return { frames, rest };
}

function sourceList(data: unknown): ApiSource[] {
  if (!Array.isArray(data)) return [];
  return data as ApiSource[];
}

export async function* askStream(
  scope: string,
  question: string,
  topK: number | undefined,
  signal?: AbortSignal,
): AsyncGenerator<RemoteEvent> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${basePath(scope)}/ask/stream`, {
      method: "POST",
      headers: { Accept: "text/event-stream", "Content-Type": "application/json" },
      body: JSON.stringify({ question, ...(topK === undefined ? {} : { top_k: topK }) }),
      ...(signal ? { signal } : {}),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, null, "Бэкенд недоступен");
  }
  if (!response.ok) throw await errorFrom(response);
  if (!response.body || !response.headers.get("content-type")?.includes("text/event-stream")) {
    throw new ApiError(415, "stream_unavailable", "Потоковый ответ недоступен");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const parsed = parseFrames(buffer, done);
      buffer = parsed.rest;
      for (const frame of parsed.frames) {
        let data: unknown;
        try {
          data = JSON.parse(frame.data);
        } catch {
          continue;
        }
        if (frame.event === "phase") {
          const phase = (data as { phase?: Phase }).phase;
          if (phase) yield { type: "phase", phase };
        } else if (frame.event === "sources") {
          const sources = sourceList((data as { sources?: unknown }).sources);
          yield { type: "sources", cites: toCites(sources, scopeOf(scope)).cites };
        } else if (frame.event === "token") {
          const delta = (data as { delta?: string }).delta;
          if (delta) yield { type: "token", delta };
        } else if (frame.event === "done") {
          const payload = data as {
            model?: string | null;
            insufficient?: boolean;
            documents_used?: number;
            retrieved_chunks?: number;
          };
          yield {
            type: "done",
            insufficient: payload.insufficient === true,
            meta: {
              model: payload.model ?? "backend",
              latency: 0,
              tokens: 0,
              reason: payload.insufficient ? "Модель считает контекст недостаточным" : undefined,
            },
          };
        } else if (frame.event === "error") {
          const payload = data as { detail?: string; code?: string | null };
          throw new ApiError(503, payload.code ?? null, payload.detail ?? "Не удалось получить ответ");
        }
      }
      if (done) break;
    }
  } finally {
    reader.releaseLock();
  }
}

export function streamScopeFor(enterpriseId: string): string {
  return enterpriseId;
}

export { docId, parseDocId };
