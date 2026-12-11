import type { Answer, Cite, MessageMeta, Phase, Settings } from "./types";
import { tokens } from "./text";
import { wait } from "./wait";

export type StreamEvent =
  | { kind: "phase"; phase: Phase }
  | { kind: "cites"; cites: Cite[] }
  | { kind: "token"; delta: string }
  | { kind: "done"; meta: MessageMeta };

function pieces(text: string): string[] {
  return text.match(/\S+\s*/g) ?? [text];
}

export async function* stream(
  answer: Answer,
  settings: Settings,
  latency: number,
  signal?: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const started = Date.now();
  yield { kind: "phase", phase: "retrieving" };
  await wait(380 + Math.random() * 140, signal);
  yield { kind: "cites", cites: answer.cites };

  if (settings.rerank && answer.cites.length) {
    yield { kind: "phase", phase: "reranking" };
    await wait(220 + Math.random() * 120, signal);
  }

  yield { kind: "phase", phase: "generating" };
  for (const piece of pieces(answer.text)) {
    await wait(14 + Math.random() * 24, signal);
    yield { kind: "token", delta: piece };
  }

  yield {
    kind: "done",
    meta: {
      model: settings.model,
      latency: Math.round(latency + (Date.now() - started)),
      tokens: tokens(answer.text),
      reason: answer.reason,
    },
  };
}
