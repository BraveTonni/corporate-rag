export type DocKind = "pdf" | "docx" | "md" | "txt";

export type DocStatus = "queued" | "processing" | "ready" | "failed" | "stale";

export type Phase = "retrieving" | "reranking" | "generating";

export type MessageStatus = "streaming" | "done" | "stopped" | "abstained" | "error";

export type Feedback = "up" | "down";

export type Enterprise = {
  id: string;
  name: string;
  short: string;
  documentCount?: number;
};

export type ApiMode = "loading" | "backend" | "mock";

export type Capabilities = {
  status: string;
  app: string;
  version: string;
  llm_configured: boolean;
  mineru_configured: boolean;
  max_upload_bytes: number;
  supported_extensions: string[];
};

export type Scope = "group" | string;

export type Chunk = {
  id: string;
  docId: string;
  index: number;
  page: number;
  section: string;
  text: string;
  tokens: number;
};

export type Doc = {
  id: string;
  name: string;
  kind: DocKind;
  enterpriseId: string;
  size: number;
  pages: number;
  status: DocStatus;
  progress: number;
  stage: string;
  chunks: Chunk[];
  addedAt: string;
  raw?: string;
  error?: string | undefined;
};

export type Cite = {
  n: number;
  chunkId: string;
  docId: string;
  enterpriseId: string;
  title: string;
  page: number;
  snippet: string;
  score: number;
};

export type MessageMeta = {
  model: string;
  latency: number;
  tokens: number;
  reason?: string | undefined;
};

export type Message = {
  id: string;
  role: "user" | "assistant";
  text: string;
  cites: Cite[];
  status: MessageStatus;
  phase?: Phase | undefined;
  createdAt: string;
  feedback?: Feedback | undefined;
  meta?: MessageMeta | undefined;
};

export type Thread = {
  id: string;
  title: string;
  messages: Message[];
  createdAt: string;
};

export type Settings = {
  topK: number;
  threshold: number;
  rerank: boolean;
  chunkSize: number;
  overlap: number;
  model: string;
  temperature: number;
  maxTokens: number;
  prompt: string;
};

export type Answer = {
  text: string;
  cites: Cite[];
  abstained: boolean;
  reason?: string | undefined;
  maxScore: number;
};

export type SeedSection = {
  title: string;
  text: string;
};

export type SeedEntry = {
  name: string;
  kind: DocKind;
  enterpriseId: string;
  pages: number;
  sections: SeedSection[];
};

export type SearchResult = {
  hits: Cite[];
  nearMiss: Cite[];
  maxScore: number;
};
