// Auto mode sends one 16-bit sequence number per accepted fruit, starting at 1
// on boot. Progress contains the full ID. Local history can span many boots.
export function fruitProgress(text?: string) {
  const match = text?.match(/^#([1-9]\d{0,9}) (READY|GO LAI|DUA (?:NON|VUA|GIA)|[1-7]\/[57])$/);
  if (!match) return null;
  const id = Number(match[1]);
  const status = match[2];
  const final = status.startsWith("DUA ");
  return { id, status, final, next: final ? id + 1 : id };
}

export function acceptedId(seq: number, progress: string | undefined, previous: number) {
  const reference = fruitProgress(progress)?.id ?? previous + 1;
  const full = seq + Math.round((reference - seq) / 65536) * 65536;
  return full > previous ? full : null;
}

export function activeFruit(text: string | undefined, previous: number) {
  const progress = fruitProgress(text);
  // Ignore a stale tap or telemetry snapshot received after the final packet.
  const id = Math.max(previous + 1, progress?.next ?? 1);
  const state = progress?.id === id ? progress.status : "";
  const taps = state.match(/^([1-7])\/([57])$/);
  return {
    id,
    count: Number(taps?.[1] ?? 0),
    target: Number(taps?.[2] ?? 5),
    retry: state === "GO LAI",
  };
}
