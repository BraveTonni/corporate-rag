const STOP = new Set([
  "что",
  "как",
  "где",
  "когда",
  "зачем",
  "почему",
  "какой",
  "какая",
  "какие",
  "каков",
  "кто",
  "чем",
  "про",
  "для",
  "над",
  "под",
  "при",
  "без",
  "или",
  "если",
  "либо",
  "это",
  "этот",
  "эта",
  "эти",
  "мне",
  "нам",
  "вам",
  "они",
  "она",
  "оно",
  "был",
  "была",
  "были",
  "есть",
  "нет",
  "так",
  "там",
  "тут",
  "уже",
  "ещё",
  "еще",
  "его",
  "её",
  "их",
  "все",
  "всё",
  "также",
  "может",
  "можно",
  "нужно",
  "надо",
  "быть",
  "будет",
  "чтобы",
  "который",
  "которая",
  "которые",
  "этого",
  "этой",
  "этих",
  "тогда",
  "сколько",
  "расскажи",
  "скажи",
  "покажи",
]);

const ENDINGS = [
  "ениями",
  "ениях",
  "ением",
  "ении",
  "ение",
  "ения",
  "ению",
  "илась",
  "илось",
  "ился",
  "алась",
  "ылась",
  "аться",
  "иться",
  "иями",
  "ями",
  "ами",
  "иях",
  "ует",
  "ает",
  "яет",
  "уют",
  "ают",
  "ять",
  "ать",
  "ить",
  "еть",
  "ешь",
  "ишь",
  "ете",
  "ите",
  "ах",
  "ях",
  "ов",
  "ев",
  "ий",
  "ый",
  "ой",
  "ая",
  "ое",
  "ые",
  "их",
  "ых",
  "ым",
  "им",
  "ом",
  "ем",
  "ам",
  "ям",
  "ия",
  "ии",
  "сь",
  "ся",
  "а",
  "я",
  "о",
  "е",
  "у",
  "ю",
  "ы",
  "и",
  "й",
  "ь",
];

function cut(word: string): string {
  for (const ending of ENDINGS) {
    if (word.endsWith(ending) && word.length - ending.length >= 5) {
      return word.slice(0, -ending.length);
    }
  }
  return word;
}

export function normalize(text: string): string {
  return text.toLowerCase().replace(/ё/g, "е");
}

export function stem(word: string): string {
  if (word.length < 6) return word;
  const once = cut(word);
  return once === word ? word : cut(once);
}

export function words(text: string): string[] {
  const raw = normalize(text).match(/[a-zа-я0-9]+/g) ?? [];
  return raw.filter((word) => (word.length >= 3 || /\d/.test(word)) && !STOP.has(word)).map(stem);
}

export function sentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+/)
    .map((line) => line.trim())
    .filter((line) => line.length > 24 && /[.!?…]$/.test(line));
}

export function tokens(text: string): number {
  return Math.max(1, Math.round(text.split(/\s+/).length * 1.33));
}

export function clip(text: string, limit: number): string {
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > limit ? `${clean.slice(0, limit).trim()}…` : clean;
}

export function tidy(text: string): string {
  return text
    .replace(/\r/g, "")
    .replace(/\*\*|__/g, "")
    .replace(/\\n/g, " ")
    .replace(/\\([\\`*_{}\[\]()#+.!|>-])/g, "$1")
    .replace(/^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*$/gm, "")
    .replace(/\|/g, " ")
    .replace(/[ \t]+/g, " ")
    .replace(/\n{2,}/g, "\n")
    .trim();
}

export function overlap(a: string, b: string): number {
  const left = new Set(words(a));
  const right = words(b);
  if (!right.length) return 0;
  return right.filter((word) => left.has(word)).length / right.length;
}
