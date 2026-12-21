import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import {
  validateRelease,
  verifyPackage,
  isNewer,
  confirmed,
  decodeStatus,
  transfer,
} from "../src/services/firmware.ts";
import { decodeTelemetry } from "../src/services/bleService.ts";

const release = JSON.parse(readFileSync("public/firmware/manifest.json"));
const bytes = Uint8Array.from(readFileSync("public" + release.url));
const hash = (a) => createHash("sha256").update(a).digest("hex");
const status = (offset = 0, phase = 0, error = 0) => {
  const view = new DataView(new ArrayBuffer(24));
  new Uint8Array(view.buffer).set([1, phase, error, 1]);
  view.setUint32(4, 2026122105, true);
  view.setUint32(8, offset, true);
  view.setUint32(12, phase ? bytes.length : 0, true);
  new Uint8Array(view.buffer).set([1, 2, 3, 4, 5, 6], 16);
  return view;
};
const before = decodeStatus(status());
test("Release file, pinned P-256 signature and application digest", async () => {
  assert.equal(hash(bytes), release.sha256);
  await verifyPackage(release, bytes.buffer);
  for (const i of [9, 50, 400]) {
    const corrupted = bytes.slice();
    corrupted[i] ^= 1;
    await assert.rejects(verifyPackage({ ...release, sha256: hash(corrupted) }, corrupted.buffer));
  }
  assert.throws(() => validateRelease({ ...release, url: "https://invalid.local/firmware.bin" }));
  assert.throws(() => validateRelease({ ...release, hardware: "ESP32" }));
});
test("A newer build can patch the same version but cannot downgrade it. A successful update requires the same board on the new slot", () => {
  assert.equal(isNewer(release, "0.1.1", before.build), true);
  assert.equal(isNewer(release, release.version, release.build-1), true);
  assert.equal(isNewer(release, release.version, release.build), false);
  assert.equal(isNewer(release, release.version, release.build+1), false);
  assert.equal(isNewer(release, "0.1.1", release.build), false);
  assert.equal(isNewer(release, "0.1.10", before.build), false);
  assert.equal(isNewer(release, "unknown", before.build), false);
  const after = { ...before, build: release.build, slot: 1 };
  assert.equal(confirmed(before, after, release, release.version), true);
  for (const patch of [
    { slot: 0 },
    { healthy: false },
    { mac: "AB" },
    { error: 4 },
    { phase: 5 },
    { build: before.build },
  ])
    assert.equal(confirmed(before, { ...after, ...patch }, release, release.version), false);
  assert.equal(confirmed(before, after, release, "0.1.1"), false);
});
test("Offset acknowledgements recover a dropped burst and preserve the actual package", async () => {
  const received = new Uint8Array(bytes.length);
  let next = 0,
    dropped = false;
  async function write(data) {
    assert.ok(data.length <= 244);
    const off = new DataView(data.buffer).getUint32(0, true);
    if (!dropped && off > 1000) {
      dropped = true;
      return;
    }
    if (off !== next) return;
    received.set(data.subarray(4), off);
    next += data.length - 4;
  }
  const steps = [];
  await transfer(
    { readValue: async () => status(next, next === 0 ? 0 : next === bytes.length ? 4 : 3) },
    { writeValue: write },
    bytes,
    before,
    (step, n) => steps.push([step, n]),
  );
  assert.ok(dropped);
  assert.equal(hash(received), release.sha256);
  assert.deepEqual(steps.at(-1), ["reboot", 100]);
  assert.ok(steps.every(([s]) => s !== "success"));
});
test("Busy board and mismatched identity never receive a write", async () => {
  for (const v of [status(128, 3), status()]) {
    if (!v.getUint8(1)) v.setUint8(16, 55);
    let writes = 0;
    await assert.rejects(
      transfer(
        { readValue: async () => v },
        { writeValue: async () => writes++ },
        bytes,
        before,
        () => {},
      ),
    );
    assert.equal(writes, 0);
  }
});
test("Telemetry shows real battery and does not convert missing ADC readings to a percentage", () => {
  const v = new DataView(new ArrayBuffer(8));
  assert.equal(decodeTelemetry(v).batteryPct, undefined);
  v.setUint16(0, 8121, true);
  v.setUint8(2, 95);
  v.setUint8(7, 1);
  const t = decodeTelemetry(v);
  assert.deepEqual([t.batteryMv, t.batteryPct, t.selfTestOk], [8121, 95, true]);
});
