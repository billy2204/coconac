import assert from "node:assert/strict";
import test from "node:test";
import { decodeInferencePacket } from "../src/services/bleService.ts";
import { aggregateFruit, exportFruitsToCsv } from "../src/utils/coconut.ts";
import { receive, emptySession } from "../src/session.ts";

const packet = () =>
  new DataView(
    Uint8Array.from(Buffer.from("01270003022c0450019421000000088e008e08", "hex")).buffer,
  );
const reading = (seqId, probs = [10, 80, 10]) => ({
  ...decodeInferencePacket(packet()),
  seqId,
  probs,
});
const run = (rows) => rows.reduce((s, t, i) => receive(s, t, 1000 * i), emptySession);
test("CoCoNac v1 packet from device and malformed values", () => {
  const p = packet();
  const t = decodeInferencePacket(p);
  assert.deepEqual(
    [t.seqId, t.classId, t.probs, t.latencyTotalMs],
    [39, "overmature", [10.68, 3.36, 85.96], 2190],
  );
  assert.equal(decodeInferencePacket(new DataView(new ArrayBuffer(18))), null);
  for (const i of [0, 3, 4, 6, 12]) {
    const invalid = packet();
    invalid.setUint8(i, 255);
    assert.equal(decodeInferencePacket(invalid), null);
  }
});
test("five valid taps, duplicates and quality flags excluded, result remains until next fruit", () => {
  const s = run([
    reading(1),
    reading(1),
    { ...reading(2), qualityFlag: "CLIPPING" },
    reading(3),
    reading(4),
    reading(5),
  ]);
  assert.equal(s.taps.length, 4);
  assert.equal(aggregateFruit(s.taps).finalClass, "uncertain");
  const done = receive(s, reading(6), 6200);
  assert.equal(done.result.finalClass, "mature");
  assert.equal(aggregateFruit(done.taps).finalConfidence, 80);
  assert.equal(receive(done, reading(7), 20000), done);
  assert.equal(
    exportFruitsToCsv([
      { ...done.result, taps: done.taps, createdAt: "2026-12-18", coconutId: "BT-001" },
    ])
      .split("\n")[1]
      .split(",")[2],
    "",
  );
});
test("four votes of five, five of seven, or inconclusive", () => {
  const a = (i) => reading(i, [95, 3, 2]);
  const b = (i) => reading(i, [5, 85, 10]);
  assert.equal(run([a(1), a(2), a(3), b(4), a(5)]).result.finalClass, "premature");
  const split = [a(1), a(2), a(3), b(4), b(5), a(6)];
  assert.equal(run(split).result, null);
  assert.equal(run([...split, a(7)]).result.finalClass, "premature");
  assert.equal(run([...split, b(7)]).result.finalClass, "uncertain");
  assert.equal(
    run(Array.from({ length: 7 }, (_, i) => reading(i, [55, 40, 5]))).result.finalClass,
    "uncertain",
  );
});
test("timeout, sequence wrap, changed number of classes and two-class firmware", () => {
  const s = run([reading(65535), reading(0)]);
  assert.equal(s.taps.length, 2);
  assert.equal(receive(s, reading(1), 11000).taps.length, 1);
  assert.equal(receive(s, reading(1, [30, 70]), 2000).taps.length, 1);
  assert.equal(
    run(Array.from({ length: 5 }, (_, i) => reading(i, [30, 70]))).result.finalClass,
    "overmature",
  );
});
