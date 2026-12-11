"use client";

import { sleep } from "./wait";
import type { Dispatch } from "./reducer";
import type { ApiMode, Doc, Settings } from "./types";
import { accepted, draft, index, read } from "./api";
import {
  ApiError,
  document as documentRemote,
  processDocument,
  removeDocument,
  reprocessDocument,
  upload as uploadRemote,
} from "./backend";
import { seedRaw } from "./seed";
import { toast } from "@heroui/react";

export type Ingest = {
  upload: (files: File[], enterpriseId: string, settings: Settings, mode: ApiMode) => Promise<void>;
  reindex: (doc: Doc, settings: Settings, mode: ApiMode) => Promise<void>;
  removeDoc: (doc: Doc, mode: ApiMode, options?: { silent?: boolean }) => Promise<void>;
  clearDocs: (count: number) => void;
};

const POLL_INTERVAL_MS = 2000;
const POLL_TIMEOUT_MS = 300_000;

async function waitForDocument(doc: Doc, dispatch: Dispatch): Promise<Doc> {
  const deadline = Date.now() + POLL_TIMEOUT_MS;
  let current = doc;
  while (Date.now() < deadline) {
    await sleep(POLL_INTERVAL_MS);
    try {
      const next = await documentRemote(current);
      dispatch({ type: "doc/replace", id: current.id, doc: next });
      current = next;
      if (next.status === "ready" || next.status === "failed") return next;
    } catch {
      // A transient backend error must not abort polling.
    }
  }
  return current;
}

export function createIngest(dispatch: Dispatch): Ingest {
  const upload = async (files: File[], enterpriseId: string, settings: Settings, mode: ApiMode) => {
    let position = 0;
    for (const file of files) {
      position += 1;
      const doc = draft(file, position, enterpriseId);
      dispatch({ type: "doc/add", doc });

      if (!accepted(file, mode === "backend" ? "backend" : "mock")) {
        const reason =
          mode === "backend"
            ? "Сервер принимает pdf, docx, xlsx, pptx, html, md и txt"
            : "Демо-режим принимает только .md и .txt";
        dispatch({
          type: "doc/patch",
          id: doc.id,
          patch: { status: "failed", stage: "Ошибка", progress: 0, error: reason },
        });
        toast.danger(`«${file.name}» не принят`, { description: reason });
        continue;
      }

      if (mode === "backend") {
        dispatch({ type: "doc/patch", id: doc.id, patch: { status: "processing", stage: "Загрузка", progress: 8 } });
        try {
          const uploaded = await uploadRemote(enterpriseId, file);
          dispatch({
            type: "doc/replace",
            id: doc.id,
            doc: { ...uploaded, status: "queued", stage: "В очереди", progress: 20 },
          });
          dispatch({
            type: "doc/patch",
            id: uploaded.id,
            patch: { status: "processing", stage: "Индексация на сервере", progress: 35 },
          });
          let processing = uploaded;
          try {
            processing = await processDocument(uploaded);
          } catch (error) {
            if (!(error instanceof ApiError) || error.status !== 409) throw error;
            processing = await documentRemote(uploaded);
          }
          dispatch({
            type: "doc/replace",
            id: uploaded.id,
            doc: { ...processing, status: "processing", stage: "Индексация на сервере", progress: 55 },
          });
          const final = await waitForDocument(processing, dispatch);
          if (final.status === "failed") {
            toast.danger(`«${file.name}» не проиндексирован`, {
              description: final.error ?? "Ошибка обработки на сервере",
            });
          } else {
            toast.success(`«${file.name}» проиндексирован`, { description: "Документ доступен в поиске" });
          }
        } catch (error) {
          const reason = error instanceof Error ? error.message : "Не удалось загрузить файл";
          dispatch({
            type: "doc/patch",
            id: doc.id,
            patch: { status: "failed", stage: "Ошибка", progress: 0, error: reason },
          });
          toast.danger(`«${file.name}» не загружен`, { description: reason });
        }
        continue;
      }

      dispatch({ type: "doc/patch", id: doc.id, patch: { status: "processing", stage: "Читаю файл", progress: 12 } });
      try {
        const text = await read(file);
        dispatch({ type: "doc/patch", id: doc.id, patch: { stage: "Режу на фрагменты", progress: 42 } });
        await sleep(320);
        dispatch({ type: "doc/patch", id: doc.id, patch: { stage: "Строю индекс", progress: 76 } });
        await sleep(380);
        dispatch({ type: "doc/patch", id: doc.id, patch: index(doc, text, settings) });
        toast.success(`«${file.name}» проиндексирован`, { description: "Документ доступен в поиске" });
      } catch (error) {
        const reason = error instanceof Error ? error.message : "Не удалось прочитать файл";
        dispatch({
          type: "doc/patch",
          id: doc.id,
          patch: { status: "failed", stage: "Ошибка", progress: 0, error: reason },
        });
        toast.danger(`«${file.name}» не проиндексирован`, { description: reason });
      }
    }
  };

  const reindex = async (doc: Doc, settings: Settings, mode: ApiMode) => {
    if (mode === "backend") {
      dispatch({
        type: "doc/patch",
        id: doc.id,
        patch: { status: "processing", stage: "Переиндексация", progress: 5, error: undefined },
      });
      try {
        const processing = await reprocessDocument(doc);
        dispatch({
          type: "doc/replace",
          id: doc.id,
          doc: { ...processing, status: "processing", stage: "Индексация на сервере", progress: 45 },
        });
        const final = await waitForDocument(processing, dispatch);
        if (final.status === "failed") {
          toast.danger("Переиндексация не удалась", { description: final.error ?? "Ошибка обработки" });
        } else {
          toast.success(`«${doc.name}» переиндексирован`, { description: "Фрагменты обновлены" });
        }
      } catch (error) {
        const reason = error instanceof Error ? error.message : "Не удалось запустить переиндексацию";
        dispatch({ type: "doc/patch", id: doc.id, patch: { status: "failed", stage: "Ошибка", error: reason } });
        toast.danger("Переиндексация не удалась", { description: reason });
      }
      return;
    }

    dispatch({
      type: "doc/patch",
      id: doc.id,
      patch: { status: "processing", progress: 4, stage: "Нарезка", error: undefined },
    });
    await sleep(260);
    dispatch({ type: "doc/patch", id: doc.id, patch: { progress: 46, stage: "Построение индекса" } });
    await sleep(340);
    const text = doc.raw ?? seedRaw(doc.id);
    if (!text) {
      dispatch({
        type: "doc/patch",
        id: doc.id,
        patch: { status: "failed", stage: "Ошибка", error: "Исходный текст недоступен" },
      });
      toast.danger("Переиндексация не удалась", { description: "Исходный текст документа недоступен" });
      return;
    }
    dispatch({ type: "doc/patch", id: doc.id, patch: index(doc, text, settings) });
    toast.success(`«${doc.name}» переиндексирован`, { description: "Фрагменты нарезаны заново" });
  };

  const removeDoc = async (doc: Doc, mode: ApiMode, options?: { silent?: boolean }) => {
    if (mode === "backend") {
      try {
        await removeDocument(doc);
      } catch (error) {
        if (!options?.silent) {
          toast.danger(`«${doc.name}» не удалён`, {
            description: error instanceof Error ? error.message : "Ошибка сервера",
          });
        }
        return;
      }
    }
    dispatch({ type: "doc/remove", id: doc.id });
    if (!options?.silent) toast.info(`«${doc.name}» удалён из базы знаний`);
  };

  const clearDocs = (count: number) => {
    dispatch({ type: "docs/clear" });
    toast.info(count ? `Удалено документов: ${count}` : "В базе нет загруженных документов");
  };

  return { upload, reindex, removeDoc, clearDocs };
}

export function incoming(files: FileList | null): File[] {
  return files ? Array.from(files) : [];
}
