import { test } from "node:test";
import assert from "node:assert/strict";
import { acceptedId, activeFruit, fruitProgress } from "../src/fruitId.ts";

test("A result reserves the next ID without another tap or a second increment", () => {
  const id = acceptedId(8, "#8 4/5", 7);
  assert.equal(id, 8);
  for (const text of ["#8 4/5", "#8 DUA NON", "#9 READY", undefined]) {
    assert.deepEqual(activeFruit(text, id), { id: 9, count: 0, target: 5, retry: false });
    assert.equal(acceptedId(8, text, id), null);
  }
  assert.equal(acceptedId(9, "#9 DUA GIA", id), 9);
  assert.equal(activeFruit("#9 1/5", id).count, 1);
});
test("Retry, timeout and extra taps keep the same device ID", () => {
  for (const text of ["#2 5/7", "#2 6/7", "#2 GO LAI", "#2 READY"]) {
    assert.equal(activeFruit(text, 1).id, 2);
  }
  assert.equal(activeFruit("#2 GO LAI", 1).retry, true);
  assert.equal(activeFruit("#2 6/7", 1).target, 7);
  assert.equal(fruitProgress("#2 DUA BAD"), null);
});
test("Reconnect and reboot use firmware IDs independently of browser history", () => {
  assert.equal(activeFruit("#33 DUA VUA", 0).id, 34);
  assert.equal(activeFruit("#34 READY", 0).id, 34);
  assert.equal(activeFruit("#1 READY", 0).id, 1);
  assert.equal(acceptedId(0, "#65536 4/5", 65535), 65536);
  assert.equal(acceptedId(65535, "#65537 READY", 65536), null);
});
