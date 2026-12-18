import type { TapReading } from "./types";
import { aggregateFruit } from "./utils/coconut.ts";

export const IDLE_MS = 10000;
export type Session = {
  taps: TapReading[];
  lastAt: number;
  lastSeq: number | null;
  result: ReturnType<typeof aggregateFruit> | null;
};
export const emptySession: Session = { taps: [], lastAt: 0, lastSeq: null, result: null };

export function receive(state: Session, tap: TapReading, now: number): Session {
  if (state.result || tap.seqId === state.lastSeq || tap.qualityFlag !== "OK") return state;
  const reset = now - state.lastAt >= IDLE_MS || state.taps[0]?.probs.length !== tap.probs.length;
  const previous = reset ? [] : state.taps;
  const taps = [...previous, { ...tap, tapIdx: previous.length + 1 }];
  const estimate = aggregateFruit(taps);
  return {
    taps,
    lastAt: now,
    lastSeq: tap.seqId,
    result: estimate.finalClass !== "uncertain" || taps.length === 7 ? estimate : null,
  };
}
