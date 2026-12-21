import { test } from "node:test";
import assert from "node:assert/strict";
import { translate } from "../src/translations.ts";
import { CLASS_META, qualityWarningText } from "../src/utils/coconut.ts";

test("Language changes cover controls, maturity descriptions and tap warnings", () => {
  assert.equal(translate("en", "Lịch sử"), "History");
  assert.equal(translate("vi", "Hướng dẫn"), "Hướng dẫn");
  for (const value of [
    ...Object.values(CLASS_META).map((item) => item.desc),
    ...["NO_ONSET", "LOW_SIGNAL", "CLIPPING"].map(qualityWarningText),
  ]) {
    assert.notEqual(translate("en", value), value);
    assert.equal(translate("vi", value), value);
  }
});
test("Device codes survive translation and unknown text stays intact", () => {
  assert.equal(translate("en", "Máy báo lỗi ghi firmware (12)."), "Firmware write error (12).");
  assert.equal(translate("en", "ESP32-S3 N16R8"), "ESP32-S3 N16R8");
});
