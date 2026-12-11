export const PRESETS = {
  precise: { label: "Точный", topK: 3, threshold: 0.55, rerank: true },
  balanced: { label: "Сбалансированный", topK: 5, threshold: 0.32, rerank: false },
  wide: { label: "Широкий", topK: 10, threshold: 0.18, rerank: false },
} as const;

export const DEFAULT_SETTINGS = {
  topK: PRESETS.balanced.topK,
  threshold: PRESETS.balanced.threshold,
  rerank: PRESETS.balanced.rerank,
  chunkSize: 512,
  overlap: 64,
  model: "rag-base",
  temperature: 0.2,
  maxTokens: 1024,
  prompt:
    "Отвечай только по предоставленным фрагментам документов. " +
    "Если ответа в них нет — скажи, что в загруженных документах ответа нет. " +
    "Ссылайся на фрагменты номерами в квадратных скобках.",
};

export const MODELS = [
  { id: "rag-base", label: "RAG Base" },
  { id: "rag-fast", label: "RAG Fast" },
  { id: "rag-pro", label: "RAG Pro" },
];

export const GROUP = "group";

export const ENTERPRISES = [
  { id: GROUP, name: "Группа компаний «Нефрит»", short: "Группа" },
  { id: "north", name: "Нефрит-Север", short: "Север" },
  { id: "south", name: "Нефрит-Юг", short: "Юг" },
  { id: "logistics", name: "Нефрит-Логистика", short: "Логистика" },
  { id: "service", name: "Нефрит-Сервис", short: "Сервис" },
];

export const KINDS = ["pdf", "docx", "md", "txt"] as const;

export const API_URL = process.env["NEXT_PUBLIC_API_URL"] ?? "http://localhost:8000";

export const API_MODE = process.env["NEXT_PUBLIC_API_MODE"] === "backend" ? "backend" : "mock";
