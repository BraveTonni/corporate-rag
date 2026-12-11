import type { Answer, Cite, SearchResult, Settings } from "./types";
import { clip, sentences, tidy, tokens, words } from "./text";

function ranked(snippet: string, question: string): { sentence: string; score: number }[] {
  const terms = new Set(words(question));
  return sentences(tidy(snippet))
    .map((sentence) => {
      const found = words(sentence);
      const matched = found.filter((word) => terms.has(word)).length;
      const coverage = matched / Math.max(1, terms.size);
      const numeric = found.some((word) => /\d/.test(word)) ? 0.12 : 0;
      return { sentence, score: coverage + numeric + matched * 0.02 };
    })
    .sort((a, b) => b.score - a.score)
    .filter((item) => item.score > 0.05 && !item.sentence.endsWith("…"));
}

function mark(sentence: string, n: number): string {
  const punct = sentence.match(/[.!?…]$/)?.[0] ?? ".";
  const core = sentence.replace(/[.!?…]+$/, "").trim();
  return `${core}${punct}[${n}]`;
}

export function compose(question: string, result: SearchResult): Answer {
  const { hits, nearMiss, maxScore } = result;

  if (!hits.length) {
    const reason = nearMiss.length ? "threshold_not_met" : "no_relevant_chunks";
    const text = nearMiss.length
      ? "В загруженных документах нет уверенного ответа на этот вопрос: ближайшие фрагменты слишком слабо связаны с запросом. Попробуйте переформулировать вопрос или понизить порог релевантности в настройках."
      : "В загруженных документах нет ответа на этот вопрос. Похоже, нужного материала в базе знаний пока нет.";
    return { text, cites: [], abstained: true, reason, maxScore };
  }

  const picked: { sentence: string; n: number; score: number }[] = [];
  for (const hit of hits.slice(0, 3)) {
    for (const item of ranked(hit.snippet, question)) {
      if (!picked.some((candidate) => candidate.sentence === item.sentence)) {
        picked.push({ sentence: item.sentence, n: hit.n, score: item.score });
      }
    }
  }

  const chosen = picked.sort((a, b) => b.score - a.score).slice(0, 3);
  if (chosen.length) {
    return {
      text: chosen.map((item) => mark(item.sentence, item.n)).join(" "),
      cites: hits,
      abstained: false,
      maxScore,
    };
  }

  const [first] = hits;
  if (!first) {
    return {
      text: "В загруженных документах нет ответа на этот вопрос.",
      cites: [],
      abstained: true,
      reason: "no_relevant_chunks",
      maxScore,
    };
  }
  return { text: `${clip(tidy(first.snippet), 220)} [${first.n}].`, cites: hits, abstained: false, maxScore };
}

export function usage(text: string, settings: Settings) {
  return { tokens: tokens(text), model: settings.model };
}

export function citeLabel(cite: Cite): string {
  return `${cite.title}, стр. ${cite.page}`;
}
