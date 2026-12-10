import type { Chunk, Cite, Doc, SearchResult, Settings } from "./types";
import { clip, sentences, words } from "./text";

type Row = {
  chunk: Chunk;
  doc: Doc;
  tokens: number;
};

export type Index = {
  rows: Row[];
  idf: Map<string, number>;
};

function countTerms(text: string): Map<string, number> {
  const counts = new Map<string, number>();
  for (const term of words(text)) {
    counts.set(term, (counts.get(term) ?? 0) + 1);
  }
  return counts;
}

export function build(docs: Doc[]): Index {
  const rows = docs
    .filter((doc) => doc.status === "ready")
    .flatMap((doc) => doc.chunks.map((chunk) => ({ chunk, doc, tokens: words(chunk.text).length })));

  const frequency = new Map<string, number>();
  for (const row of rows) {
    const text = `${row.doc.name} ${row.chunk.section} ${row.chunk.text}`;
    for (const term of new Set(words(text))) {
      frequency.set(term, (frequency.get(term) ?? 0) + 1);
    }
  }

  const idf = new Map<string, number>();
  for (const [term, df] of frequency) {
    idf.set(term, Math.log(1 + rows.length / df));
  }

  return { rows, idf };
}

function weight(index: Index, term: string): number {
  return index.idf.get(term) ?? Math.log(1 + index.rows.length / 0.5);
}

function relevance(index: Index, row: Row, terms: string[], total: number): number {
  if (!total) return 0;
  const counts = countTerms(`${row.doc.name} ${row.chunk.section} ${row.chunk.text}`);
  let matched = 0;
  for (const term of terms) {
    const count = counts.get(term) ?? 0;
    if (count > 0) {
      const boost = 1 + 0.08 * Math.min(count - 1, 3);
      const heading = row.chunk.section.toLowerCase().includes(term) ? 1.15 : 1;
      matched += weight(index, term) * boost * heading;
    }
  }
  const coverage = Math.min(1, matched / total);

  let proximity = 0;
  for (const sentence of sentences(row.chunk.text)) {
    const found = new Set(words(sentence));
    let inside = 0;
    for (const term of terms) {
      if (found.has(term)) inside += weight(index, term);
    }
    proximity = Math.max(proximity, Math.min(1, inside / total));
  }

  return Math.min(1, coverage * 0.65 + proximity * 0.35);
}

function cite(row: Row, n: number, score: number): Cite {
  return {
    n,
    chunkId: row.chunk.id,
    docId: row.doc.id,
    enterpriseId: row.doc.enterpriseId,
    title: row.doc.name,
    page: row.chunk.page,
    snippet: clip(row.chunk.text, 420),
    score,
  };
}

export function search(index: Index, question: string, settings: Settings): SearchResult {
  const terms = [...new Set(words(question))];
  const total = terms.reduce((sum, term) => sum + weight(index, term), 0);
  if (!terms.length || !total) {
    return { hits: [], nearMiss: [], maxScore: 0 };
  }

  const scored = index.rows
    .map((row) => ({ row, score: relevance(index, row, terms, total) }))
    .filter((item) => item.score > 0.02)
    .sort((a, b) => b.score - a.score);

  const maxScore = scored[0]?.score ?? 0;
  const relevant = scored.filter((item) => item.score >= settings.threshold);

  if (settings.rerank) {
    relevant.sort((a, b) => {
      const left = a.score + words(a.row.chunk.section).filter((term) => terms.includes(term)).length * 0.01;
      const right = b.score + words(b.row.chunk.section).filter((term) => terms.includes(term)).length * 0.01;
      return right - left;
    });
  }

  const hits = relevant.slice(0, settings.topK).map((item, i) => cite(item.row, i + 1, item.score));
  const nearMiss = scored
    .filter((item) => item.score < settings.threshold)
    .slice(0, 3)
    .map((item) => cite(item.row, 0, item.score));

  return { hits, nearMiss, maxScore };
}
