import {
  askKnowledge,
  deleteDocument,
  getDocument,
  health,
  listDocuments,
  processDocument,
  searchKnowledge,
  uploadDocument,
} from "./sdk/generated/sdk.gen";
import type { Error as ApiError } from "./sdk/generated/types.gen";
import type { Answer, Doc, SearchResult } from "./types";
import { parseDocId, toAnswer, toDoc, toSearchResult } from "./sdk/mapping";

function failure(error: unknown): Error {
  if (error && typeof error === "object" && "detail" in error) {
    return new Error(String((error as ApiError).detail));
  }
  return new Error("Бэкенд недоступен");
}

export async function alive(): Promise<boolean> {
  const { error } = await health();
  return !error;
}

export async function docs(enterpriseId: string, limit = 50): Promise<Doc[]> {
  const { data, error } = await listDocuments({
    path: { enterprise_id: enterpriseId },
    query: { limit },
  });
  if (error) throw failure(error);
  return data.items.map(toDoc);
}

export async function doc(enterpriseId: string, documentId: string): Promise<Doc> {
  const { id } = parseDocId(documentId);
  const { data, error } = await getDocument({
    path: { enterprise_id: enterpriseId, document_id: id },
  });
  if (error) throw failure(error);
  return toDoc(data);
}

export async function ask(enterpriseId: string, question: string, topK?: number): Promise<Answer> {
  const { data, error } = await askKnowledge({
    path: { enterprise_id: enterpriseId },
    body: { question, ...(topK === undefined ? {} : { top_k: topK }) },
  });
  if (error) throw failure(error);
  return toAnswer(data, enterpriseId);
}

export async function search(enterpriseId: string, query: string, topK?: number): Promise<SearchResult> {
  const { data, error } = await searchKnowledge({
    path: { enterprise_id: enterpriseId },
    body: { query, ...(topK === undefined ? {} : { top_k: topK }) },
  });
  if (error) throw failure(error);
  return toSearchResult(data.results, enterpriseId);
}

export async function upload(enterpriseId: string, file: File): Promise<Doc> {
  const { data, error } = await uploadDocument({
    path: { enterprise_id: enterpriseId },
    body: { file, title: file.name },
  });
  if (error) throw failure(error);
  return toDoc(data);
}

export async function process(enterpriseId: string, documentId: string): Promise<Doc> {
  const { id } = parseDocId(documentId);
  const { data, error } = await processDocument({
    path: { enterprise_id: enterpriseId, document_id: id },
  });
  if (error) throw failure(error);
  return toDoc(data);
}

export async function remove(enterpriseId: string, documentId: string): Promise<void> {
  const { id } = parseDocId(documentId);
  const { error } = await deleteDocument({
    path: { enterprise_id: enterpriseId, document_id: id },
  });
  if (error) throw failure(error);
}
