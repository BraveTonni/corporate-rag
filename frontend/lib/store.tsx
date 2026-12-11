"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef, type ReactNode } from "react";
import type { Answer, Doc, Feedback, Settings, Thread } from "./types";
import { GROUP } from "./config";
import { inScope } from "./scope";
import { initialState, reducer, type State, type Theme } from "./reducer";
import { query, stream } from "./api";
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

type Store = State & {
  active: Thread | null;
  scoped: Doc[];
  send: (text: string) => void;
  stop: () => void;
  retry: (messageId: string) => void;
  rate: (messageId: string, value: Feedback) => void;
  upload: (files: File[], enterpriseId: string) => Promise<void>;
  reindex: (docId: string) => Promise<void>;
  removeDoc: (docId: string) => void;
  clearDocs: () => void;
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
    };
  } catch {
    return null;
  }
}

function persist(state: State): void {
  const docs = state.docs.filter((doc) => !doc.id.startsWith("seed_"));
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
        const stopped = error instanceof DOMException && error.name === "AbortError";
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
      const started = performance.now();
      const answer = query(inScope(current.docs, current.scope), value, current.settings);
      void generate(threadId, messageId, answer, current.settings, Math.round(performance.now() - started));
    },
    [generate],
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
      const started = performance.now();
      const answer = query(inScope(current.docs, current.scope), question, current.settings);
      void generate(thread.id, messageId, answer, current.settings, Math.round(performance.now() - started));
    },
    [generate],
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
    (files: File[], enterpriseId: string) => ingest.upload(files, enterpriseId, stateRef.current.settings),
    [ingest],
  );
  const reindex = useCallback(
    async (docId: string) => {
      const doc = stateRef.current.docs.find((item) => item.id === docId);
      if (doc) await ingest.reindex(doc, stateRef.current.settings);
    },
    [ingest],
  );
  const removeDoc = useCallback(
    (docId: string) => {
      const doc = stateRef.current.docs.find((item) => item.id === docId);
      if (doc) ingest.removeDoc(doc);
    },
    [ingest],
  );
  const clearDocs = useCallback(
    () => ingest.clearDocs(stateRef.current.docs.filter((doc) => !doc.id.startsWith("seed_")).length),
    [ingest],
  );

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
