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
  model: "deepseek-chat",
  temperature: 0.1,
  maxTokens: 1200,
  prompt:
    "Отвечай только по предоставленным фрагментам документов. " +
    "Если ответа в них нет — скажи, что в загруженных документах ответа нет. " +
    "Ссылайся на фрагменты номерами в квадратных скобках.",
};

export const MODELS = [
  { id: "deepseek-chat", label: "DeepSeek Chat" },
  { id: "deepseek-reasoner", label: "DeepSeek Reasoner" },
];

export const GROUP = "group";
export const DEFAULT_ENTERPRISE = "mielta";

// Demo tenant identifiers are stable contract values shared with the seed
// corpus mapping; display names are intentionally generic for the public repo.
export const ENTERPRISES = [
  { id: GROUP, name: "Группа компаний", short: "Группа" },
  { id: "mielta", name: "Предприятие A", short: "Предприятие A" },
  { id: "smartagro", name: "Предприятие B", short: "Предприятие B" },
  { id: "agrodinamika", name: "Предприятие C", short: "Предприятие C" },
];

export const KINDS = ["pdf", "docx", "md", "txt"] as const;

export const API_URL = process.env["NEXT_PUBLIC_API_URL"] ?? "http://localhost:8000";

export type EnvApiMode = "auto" | "backend" | "mock";

const rawMode = process.env["NEXT_PUBLIC_API_MODE"];
export const API_MODE: EnvApiMode = rawMode === "backend" || rawMode === "mock" ? rawMode : "auto";
