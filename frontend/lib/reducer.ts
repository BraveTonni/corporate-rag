import type { ApiMode, Capabilities, Doc, Enterprise, Message, Settings, Thread } from "./types";
import { DEFAULT_SETTINGS, ENTERPRISES, GROUP } from "./config";
import { seedDocs } from "./seed";

export type Theme = "light" | "dark" | "system";

export type State = {
  docs: Doc[];
  threads: Thread[];
  activeId: string | null;
  settings: Settings;
  scope: string;
  theme: Theme;
  mode: ApiMode;
  enterprises: Enterprise[];
  capabilities: Capabilities | null;
};

export const initialState: State = {
  docs: seedDocs(),
  threads: [],
  activeId: null,
  settings: DEFAULT_SETTINGS,
  scope: GROUP,
  theme: "dark",
  mode: "loading",
  enterprises: ENTERPRISES,
  capabilities: null,
};

export type Action =
  | { type: "hydrate"; state: State }
  | {
      type: "boot/ready";
      mode: "backend" | "mock";
      docs: Doc[];
      enterprises: Enterprise[];
      capabilities: Capabilities | null;
    }
  | { type: "docs/replace"; docs: Doc[] }
  | { type: "doc/replace"; id: string; doc: Doc }
  | { type: "enterprises/set"; enterprises: Enterprise[] }
  | { type: "thread/new"; thread: Thread }
  | { type: "thread/open"; id: string }
  | { type: "thread/remove"; id: string }
  | { type: "thread/clear" }
  | { type: "message/add"; threadId: string; message: Message }
  | { type: "message/patch"; threadId: string; id: string; patch: Partial<Message> }
  | { type: "message/append"; threadId: string; id: string; delta: string }
  | { type: "doc/add"; doc: Doc }
  | { type: "doc/patch"; id: string; patch: Partial<Doc> }
  | { type: "doc/remove"; id: string }
  | { type: "docs/clear" }
  | { type: "settings/update"; patch: Partial<Settings> }
  | { type: "scope/set"; scope: string }
  | { type: "theme/set"; theme: Theme };

export type Dispatch = (action: Action) => void;

function patchThread(state: State, id: string, next: (thread: Thread) => Thread): State {
  return { ...state, threads: state.threads.map((thread) => (thread.id === id ? next(thread) : thread)) };
}

function patchMessage(state: State, threadId: string, id: string, next: (message: Message) => Message): State {
  return patchThread(state, threadId, (thread) => ({
    ...thread,
    messages: thread.messages.map((message) => (message.id === id ? next(message) : message)),
  }));
}

export function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "hydrate":
      return action.state;
    case "boot/ready":
      return {
        ...state,
        mode: action.mode,
        docs: action.docs,
        enterprises: action.enterprises,
        capabilities: action.capabilities,
      };
    case "docs/replace":
      return { ...state, docs: action.docs };
    case "doc/replace":
      return {
        ...state,
        docs: state.docs.map((doc) => (doc.id === action.id ? action.doc : doc)),
      };
    case "enterprises/set":
      return { ...state, enterprises: action.enterprises };
    case "thread/new":
      return { ...state, threads: [action.thread, ...state.threads], activeId: action.thread.id };
    case "thread/open":
      return { ...state, activeId: action.id };
    case "thread/remove": {
      const threads = state.threads.filter((thread) => thread.id !== action.id);
      return { ...state, threads, activeId: state.activeId === action.id ? (threads[0]?.id ?? null) : state.activeId };
    }
    case "thread/clear":
      return { ...state, threads: [], activeId: null };
    case "message/add":
      return patchThread(state, action.threadId, (thread) => ({
        ...thread,
        messages: [...thread.messages, action.message],
      }));
    case "message/patch":
      return patchMessage(state, action.threadId, action.id, (message) => ({ ...message, ...action.patch }));
    case "message/append":
      return patchMessage(state, action.threadId, action.id, (message) => ({
        ...message,
        text: message.text + action.delta,
      }));
    case "doc/add":
      return { ...state, docs: [action.doc, ...state.docs] };
    case "doc/patch":
      return { ...state, docs: state.docs.map((doc) => (doc.id === action.id ? { ...doc, ...action.patch } : doc)) };
    case "doc/remove":
      return { ...state, docs: state.docs.filter((doc) => doc.id !== action.id) };
    case "docs/clear":
      return { ...state, docs: state.docs.filter((doc) => doc.id.startsWith("seed_")) };
    case "settings/update":
      return { ...state, settings: { ...state.settings, ...action.patch } };
    case "scope/set":
      return { ...state, scope: action.scope };
    case "theme/set":
      return { ...state, theme: action.theme };
    default:
      return state;
  }
}
