"use client";

import { sleep } from "./wait";
import type { RefObject } from "react";
import type { Dispatch, State } from "./reducer";
import { accepted, draft, failed, index, read } from "./api";
import { seedRaw } from "./seed";
import { toast } from "@heroui/react";

export type Ingest = {
  upload: (files: File[], enterpriseId: string) => Promise<void>;
  reindex: (docId: string) => Promise<void>;
  removeDoc: (docId: string) => void;
  clearDocs: () => void;
};

export function createIngest(dispatch: Dispatch, stateRef: RefObject<State>): Ingest {
  const upload = async (files: File[], enterpriseId: string) => {
    let position = 0;
    for (const file of files) {
      position += 1;
      if (!accepted(file)) {
        dispatch({ type: "doc/add", doc: failed(file, "Демо-режим принимает только .md и .txt", position, enterpriseId) });
        toast.danger(`«${file.name}» не принят`, { description: "PDF и DOCX требуют серверного парсера" });
        continue;
      }

      const doc = draft(file, position, enterpriseId);
      dispatch({ type: "doc/add", doc });
      dispatch({ type: "doc/patch", id: doc.id, patch: { status: "processing", stage: "Читаю файл", progress: 12 } });

      try {
        const text = await read(file);
        dispatch({ type: "doc/patch", id: doc.id, patch: { stage: "Режу на фрагменты", progress: 42 } });
        await sleep(320);
        dispatch({ type: "doc/patch", id: doc.id, patch: { stage: "Строю индекс", progress: 76 } });
        await sleep(380);
        dispatch({ type: "doc/patch", id: doc.id, patch: index(doc, text, stateRef.current.settings) });
        toast.success(`«${file.name}» проиндексирован`, { description: "Документ доступен в поиске" });
      } catch (error) {
        const reason = error instanceof Error ? error.message : "Не удалось прочитать файл";
        dispatch({ type: "doc/patch", id: doc.id, patch: { status: "failed", stage: "Ошибка", progress: 0, error: reason } });
        toast.danger(`«${file.name}» не проиндексирован`, { description: reason });
      }
    }
  };

  const reindex = async (docId: string) => {
    const doc = stateRef.current.docs.find((item) => item.id === docId);
    if (!doc) return;
    dispatch({ type: "doc/patch", id: docId, patch: { status: "processing", progress: 4, stage: "Нарезка", error: undefined } });
    await sleep(260);
    dispatch({ type: "doc/patch", id: docId, patch: { progress: 46, stage: "Построение индекса" } });
    await sleep(340);
    const text = doc.raw ?? seedRaw(doc.id);
    if (!text) {
      dispatch({ type: "doc/patch", id: docId, patch: { status: "failed", stage: "Ошибка", error: "Исходный текст недоступен" } });
      toast.danger("Переиндексация не удалась", { description: "Исходный текст документа недоступен" });
      return;
    }
    dispatch({ type: "doc/patch", id: docId, patch: index(doc, text, stateRef.current.settings) });
    toast.success(`«${doc.name}» переиндексирован`, { description: "Фрагменты нарезаны заново" });
  };

  const removeDoc = (docId: string) => {
    const doc = stateRef.current.docs.find((item) => item.id === docId);
    dispatch({ type: "doc/remove", id: docId });
    if (doc) toast.info(`«${doc.name}» удалён из базы знаний`);
  };

  const clearDocs = () => {
    const removed = stateRef.current.docs.filter((doc) => !doc.id.startsWith("seed_")).length;
    dispatch({ type: "docs/clear" });
    toast.info(removed ? `Удалено документов: ${removed}` : "В базе нет загруженных документов");
  };

  return { upload, reindex, removeDoc, clearDocs };
}

export function incoming(files: FileList | null): File[] {
  return files ? Array.from(files) : [];
}
