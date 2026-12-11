"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef, type ReactNode } from "react";
import { toast } from "@heroui/react";
import type { Answer, ApiMode, Capabilities, Doc, Enterprise, Feedback, MessageMeta, Settings, Thread } from "./types";
import { API_MODE, ENTERPRISES, GROUP } from "./config";
import { inScope } from "./scope";
import { initialState, reducer, type State, type Theme } from "./reducer";
import {
  ApiError,
  askStream,
  chunksRemote,
  documentsRemote,
  enterprisesRemote,
  healthRemote,
  query,
  searchRemote,
  stream,
} from "./api";
import { compose } from "./answer";
import { seedDocs } from "./seed";
import { createIngest } from "./ingest";
import { shortId, title } from "./format";

const KEY = "rag-studio:v1";
const THEME_KEY = "rag-studio:theme";

function readTheme(): Theme {
  if (typeof window === "undefined") return "dark";
  try {
    const value = localStorage.getItem(THEME_KEY);
    return value === "light" || value === "system" ? value : "dark";
  } catch {
    return "dark";
  }
}

function mergeEnterprises(remote: { id: string; document_count: number }[]): Enterprise[] {
  const counts = new Map(remote.map((item) => [item.id, item.document_count]));
  const known = ENTERPRISES.map((enterprise) => ({
    ...enterprise,
    documentCount: counts.get(enterprise.id) ?? 0,
  }));
  const extra = remote
    .filter((item) => !ENTERPRISES.some((enterprise) => enterprise.id === item.id))
    .map((item) => ({
      id: item.id,
      name: item.id,
      short: item.id,
      documentCount: item.document_count,
    }));
  return [...known, ...extra];
}

function scopeOf(scope: string): string {
  return scope === GROUP ? GROUP : scope;
}

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function isFallback(error: unknown): boolean {
  return error instanceof ApiError && [0, 404, 405, 415, 502, 503, 504].includes(error.status);
}

type Store = State & {
  active: Thread | null;
  scoped: Doc[];
  send: (text: string) => void;
  stop: () => void;
  retry: (messageId: string) => void;
  rate: (messageId: string, value: Feedback) => void;
  upload: (files: File[], enterpriseId: string) => Promise<void>;
  reindex: (docId: string) => Promise<void>;
  removeDoc: (docId: string) => Promise<void>;
  clearDocs: () => Promise<void>;
  loadChunks: (doc: Doc, mode: ApiMode) => Promise<void>;
  refresh: () => Promise<void>;
  update: (patch: Partial<Settings>) => void;
  setScope: (scope: string) => void;
  setTheme: (theme: Theme) => void;
  newThread: () => void;
  openThread: (id: string) => void;
  removeThread: (id: string) => void;
  clearHistory: () => void;
};

const Context = createContext<Store | null>(null);

function restore(): State | null {
  try {
    const stored = localStorage.getItem(KEY);
    if (!stored) return null;
    const saved = JSON.parse(stored) as Partial<State>;
    const settings = { ...initialState.settings, ...saved.settings };
    return {
      ...initialState,
      docs: [...seedDocs(settings), ...(saved.docs ?? [])],
      threads: saved.threads ?? [],
      activeId: saved.activeId ?? null,
      settings,
      scope: saved.scope ?? GROUP,
      theme: saved.theme ?? "dark",
      mode: "loading",
      enterprises: ENTERPRISES,
      capabilities: null,
    };
  } catch {
    return null;
  }
}

function persist(state: State): void {
  const docs = state.mode === "mock" ? state.docs.filter((doc) => !doc.id.startsWith("seed_")) : [];
  const payload = {
    docs,
    threads: state.threads,
    activeId: state.activeId,
    settings: state.settings,
    scope: state.scope,
    theme: state.theme,
  };
  localStorage.setItem(KEY, JSON.stringify(payload));
}

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initialState, (base) => ({ ...base, theme: readTheme() }));
  const stateRef = useRef(state);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);

  useEffect(() => {
    const saved = restore();
    if (saved) dispatch({ type: "hydrate", state: saved });
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => persist(state), 240);
    return () => clearTimeout(timer);
  }, [state]);

  useEffect(() => {
    const root = document.documentElement;
    const system = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const mode = state.theme === "system" ? (system ? "dark" : "light") : state.theme;
    root.classList.remove("light", "dark");
    root.classList.add(mode);
    root.dataset["theme"] = mode;
    localStorage.setItem(THEME_KEY, state.theme);
  }, [state.theme]);

  const refresh = useCallback(async () => {
    if (stateRef.current.mode !== "backend") return;
    try {
      const docs = await documentsRemote(GROUP);
      const loaded = new Map(stateRef.current.docs.map((doc) => [doc.id, doc]));
      const merged = docs.map((doc) => {
        const previous = loaded.get(doc.id);
        return previous && previous.chunks.length ? { ...doc, chunks: previous.chunks, pages: previous.pages } : doc;
      });
      dispatch({ type: "docs/replace", docs: merged });
    } catch {
      // The backend may be restarting; the next poll retries silently.
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    const boot = async () => {
      if (API_MODE === "mock") {
        dispatch({
          type: "boot/ready",
          mode: "mock",
          docs: seedDocs(stateRef.current.settings),
          enterprises: ENTERPRISES,
          capabilities: null,
        });
        return;
      }
      try {
        const capabilities: Capabilities = await healthRemote();
        const [docs, remote] = await Promise.all([documentsRemote(GROUP), enterprisesRemote()]);
        if (cancelled) return;
        dispatch({
          type: "boot/ready",
          mode: "backend",
          docs,
          enterprises: mergeEnterprises(remote),
          capabilities,
        });
      } catch {
        if (cancelled) return;
        dispatch({
          type: "boot/ready",
          mode: "mock",
          docs: seedDocs(stateRef.current.settings),
          enterprises: ENTERPRISES,
          capabilities: null,
        });
      }
    };
    void boot();
    return () => {
      cancelled = true;
    };
  }, []);

  const busy = state.docs.some((doc) => doc.status === "processing" || doc.status === "queued");

  useEffect(() => {
    if (state.mode !== "backend" || !busy) return;
    const timer = setInterval(() => void refresh(), 2500);
    return () => clearInterval(timer);
  }, [state.mode, busy, refresh]);

  const generate = useCallback(
    async (threadId: string, messageId: string, answer: Answer, settings: Settings, latency: number) => {
      const controller = new AbortController();
      abort.current = controller;
      try {
        for await (const event of stream(answer, settings, latency, controller.signal)) {
          if (event.kind === "phase") {
            dispatch({ type: "message/patch", threadId, id: messageId, patch: { phase: event.phase } });
          } else if (event.kind === "cites") {
            dispatch({ type: "message/patch", threadId, id: messageId, patch: { cites: event.cites } });
          } else if (event.kind === "token") {
            dispatch({ type: "message/append", threadId, id: messageId, delta: event.delta });
          } else {
            dispatch({
              type: "message/patch",
              threadId,
              id: messageId,
              patch: { status: answer.abstained ? "abstained" : "done", phase: undefined, meta: event.meta },
            });
          }
        }
      } catch (error) {
        const stopped = isAbort(error);
        dispatch({
          type: "message/patch",
          threadId,
          id: messageId,
          patch: { status: stopped ? "stopped" : "error", phase: undefined },
        });
      } finally {
        if (abort.current === controller) abort.current = null;
      }
    },
    [],
  );

  const answerQuestion = useCallback(
    async (threadId: string, messageId: string, question: string, current: State) => {
      const started = performance.now();
      const scope = scopeOf(current.scope);

      // Follow-ups like "а подробнее?" carry no terms of their own, so the previous
      // questions are prepended for retrieval. Long self-contained questions stay as is.
      const thread = current.threads.find((item) => item.id === threadId);
      const asked = (thread?.messages ?? [])
        .filter((message) => message.role === "user")
        .map((message) => message.text.trim())
        .filter(Boolean);
      const previous = asked.slice(-3, -1);
      const searchQuery =
        previous.length > 0 && question.trim().length < 120 ? `${previous.join(" ")} ${question}`.trim() : question;

      if (current.mode !== "backend") {
        const answer = query(inScope(current.docs, current.scope), question, current.settings);
        await generate(threadId, messageId, answer, current.settings, Math.round(performance.now() - started));
        return;
      }

      const controller = new AbortController();
      abort.current = controller;
      let received = false;
      try {
        for await (const event of askStream(scope, searchQuery, current.settings.topK, controller.signal)) {
          received = true;
          if (event.type === "phase") {
            dispatch({ type: "message/patch", threadId, id: messageId, patch: { phase: event.phase } });
          } else if (event.type === "sources") {
            dispatch({ type: "message/patch", threadId, id: messageId, patch: { cites: event.cites } });
          } else if (event.type === "token") {
            dispatch({ type: "message/append", threadId, id: messageId, delta: event.delta });
          } else {
            const meta: MessageMeta = {
              ...event.meta,
              latency: Math.round(performance.now() - started),
            };
            dispatch({
              type: "message/patch",
              threadId,
              id: messageId,
              patch: {
                status: event.insufficient ? "abstained" : "done",
                phase: undefined,
                meta,
              },
            });
          }
        }
        if (!received) throw new ApiError(0, null, "Пустой ответ сервера");
      } catch (error) {
        if (isAbort(error)) {
          dispatch({ type: "message/patch", threadId, id: messageId, patch: { status: "stopped", phase: undefined } });
          return;
        }
        if (isFallback(error)) {
          try {
            const result = await searchRemote(scope, searchQuery, current.settings.topK);
            const answer = compose(question, result);
            dispatch({
              type: "message/patch",
              threadId,
              id: messageId,
              patch: { text: "", cites: [], phase: "retrieving", status: "streaming", meta: undefined },
            });
            toast.info("LLM недоступна — показан ответ по найденным фрагментам");
            await generate(threadId, messageId, answer, current.settings, Math.round(performance.now() - started));
            return;
          } catch {
            // Fall through to the explicit error state.
          }
        }
        dispatch({ type: "message/patch", threadId, id: messageId, patch: { status: "error", phase: undefined } });
      } finally {
        if (abort.current === controller) abort.current = null;
      }
    },
    [generate],
  );

  const ask = useCallback(
    (question: string) => {
      const value = question.trim();
      if (!value) return;
      const current = stateRef.current;
      const threadId = current.activeId ?? shortId("t");
      if (!current.activeId) {
        const thread: Thread = {
          id: threadId,
          title: title(value, 46),
          messages: [],
          createdAt: new Date().toISOString(),
        };
        dispatch({ type: "thread/new", thread });
      }
      dispatch({
        type: "message/add",
        threadId,
        message: {
          id: shortId("m"),
          role: "user",
          text: value,
          cites: [],
          status: "done",
          createdAt: new Date().toISOString(),
        },
      });
      const messageId = shortId("m");
      dispatch({
        type: "message/add",
        threadId,
        message: {
          id: messageId,
          role: "assistant",
          text: "",
          cites: [],
          status: "streaming",
          phase: "retrieving",
          createdAt: new Date().toISOString(),
        },
      });
      void answerQuestion(threadId, messageId, value, current);
    },
    [answerQuestion],
  );

  const stop = useCallback(() => abort.current?.abort(), []);

  const retry = useCallback(
    (messageId: string) => {
      const current = stateRef.current;
      const thread = current.threads.find((item) => item.id === current.activeId);
      if (!thread) return;
      const at = thread.messages.findIndex((message) => message.id === messageId);
      const question = thread.messages
        .slice(0, at)
        .reverse()
        .find((message) => message.role === "user")?.text;
      if (!question) return;
      dispatch({
        type: "message/patch",
        threadId: thread.id,
        id: messageId,
        patch: { text: "", cites: [], status: "streaming", phase: "retrieving", meta: undefined },
      });
      void answerQuestion(thread.id, messageId, question, current);
    },
    [answerQuestion],
  );

  const rate = useCallback((messageId: string, value: Feedback) => {
    const current = stateRef.current;
    const thread = current.threads.find((item) => item.id === current.activeId);
    if (!thread) return;
    const message = thread.messages.find((item) => item.id === messageId);
    const next = message?.feedback === value ? undefined : value;
    dispatch({ type: "message/patch", threadId: thread.id, id: messageId, patch: { feedback: next } });
  }, []);

  const ingest = useMemo(() => createIngest(dispatch), [dispatch]);

  const upload = useCallback(
    (files: File[], enterpriseId: string) =>
      ingest.upload(files, enterpriseId, stateRef.current.settings, stateRef.current.mode),
    [ingest],
  );
  const reindex = useCallback(
    async (docId: string) => {
      const doc = stateRef.current.docs.find((item) => item.id === docId);
      if (doc) await ingest.reindex(doc, stateRef.current.settings, stateRef.current.mode);
    },
    [ingest],
  );
  const removeDoc = useCallback(
    async (docId: string) => {
      const doc = stateRef.current.docs.find((item) => item.id === docId);
      if (doc) await ingest.removeDoc(doc, stateRef.current.mode);
    },
    [ingest],
  );
  const clearDocs = useCallback(async () => {
    const current = stateRef.current;
    if (current.mode !== "backend") {
      ingest.clearDocs(current.docs.filter((doc) => !doc.id.startsWith("seed_")).length);
      return;
    }
    const targets = inScope(current.docs, current.scope);
    if (!targets.length) {
      toast.info("В этой области нет документов");
      return;
    }
    try {
      for (const doc of targets) {
        await ingest.removeDoc(doc, "backend", { silent: true });
      }
      await refresh();
      toast.info(`Удалено документов: ${targets.length}`);
    } catch {
      toast.danger("Не удалось удалить все документы");
    }
  }, [ingest, refresh]);

  const loadChunks = useCallback(async (doc: Doc, mode: ApiMode) => {
    if (mode !== "backend") return;
    try {
      const chunks = await chunksRemote(doc);
      const pages = chunks.reduce((max, chunk) => Math.max(max, chunk.page), doc.pages);
      dispatch({ type: "doc/patch", id: doc.id, patch: { chunks, pages } });
    } catch {
      toast.danger("Не удалось загрузить фрагменты документа");
    }
  }, []);

  const newThread = useCallback(() => {
    const current = stateRef.current;
    const active = current.threads.find((item) => item.id === current.activeId);
    if (active && active.messages.length === 0) return;
    dispatch({
      type: "thread/new",
      thread: { id: shortId("t"), title: "Новый чат", messages: [], createdAt: new Date().toISOString() },
    });
  }, []);

  const openThread = useCallback((id: string) => dispatch({ type: "thread/open", id }), []);
  const removeThread = useCallback((id: string) => dispatch({ type: "thread/remove", id }), []);
  const clearHistory = useCallback(() => dispatch({ type: "thread/clear" }), []);
  const update = useCallback((patch: Partial<Settings>) => dispatch({ type: "settings/update", patch }), []);
  const setScope = useCallback((scope: string) => dispatch({ type: "scope/set", scope }), []);
  const setTheme = useCallback((theme: Theme) => dispatch({ type: "theme/set", theme }), []);

  const value = useMemo<Store>(
    () => ({
      ...state,
      active: state.threads.find((thread) => thread.id === state.activeId) ?? null,
      scoped: inScope(state.docs, state.scope),
      send: ask,
      stop,
      retry,
      rate,
      upload,
      reindex,
      removeDoc,
      clearDocs,
      loadChunks,
      refresh,
      update,
      setScope,
      setTheme,
      newThread,
      openThread,
      removeThread,
      clearHistory,
    }),
    [
      state,
      ask,
      stop,
      retry,
      rate,
      upload,
      reindex,
      removeDoc,
      clearDocs,
      loadChunks,
      refresh,
      update,
      setScope,
      setTheme,
      newThread,
      openThread,
      removeThread,
      clearHistory,
    ],
  );

  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useStore(): Store {
  const store = useContext(Context);
  if (!store) throw new Error("StoreProvider не найден");
  return store;
}
