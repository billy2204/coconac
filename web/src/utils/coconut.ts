import type { FruitRecord, MaturityClass, QualityFlag, TapReading } from "../types";

export const CLASS_META = {
  premature: { desc: "Nhiều nước, cơm mỏng" },
  mature: { desc: "Cơm dày hơn, thích hợp ăn tươi" },
  overmature: { desc: "Cơm cứng, thích hợp nạo hoặc ép dầu" },
};

export function qualityWarningText(flag: QualityFlag): string {
  switch (flag) {
    case "NO_ONSET":
      return "Chưa nghe rõ tiếng gõ — đặt máy sát vỏ dừa 3–5 cm rồi gõ lại";
    case "LOW_SIGNAL":
      return "Tiếng gõ hơi nhỏ — giữ máy sát vỏ dừa và gõ lại";
    case "CLIPPING":
      return "Âm thanh bị rè hoặc quá lớn — thử gõ lại ở chỗ ít ồn hơn";
    default:
      return "";
  }
}

// Firmware v1 exposes only the averaged per-tap scores. Use the visible
// thresholds from auto_session.h. The two individual heads and the final
// OLED decision cannot be reconstructed from this Bluetooth stream.
export function aggregateFruit(taps: TapReading[]) {
  const valid = taps.filter((t) => t.qualityFlag === "OK");
  const ids: MaturityClass[] =
    valid[0]?.probs.length === 2
      ? ["immature_or_mature", "overmature"]
      : ["premature", "mature", "overmature"];
  const n = valid.length;
  const scores = ids.map((_, i) => (n ? valid.reduce((s, t) => s + t.probs[i], 0) / n : 0));
  const best = Math.max(...scores);
  const top = scores.indexOf(best);
  const second = Math.max(...scores.filter((_, i) => i !== top));
  const votes = valid.filter((t) => t.probs.indexOf(Math.max(...t.probs)) === top).length;
  const agrees = n === 7 ? votes >= 5 : votes * 5 >= 4 * n;
  const finalClass: MaturityClass =
    n >= 5 && agrees && best >= 58 && best - second >= 15 ? ids[top] : "uncertain";
  return { finalClass, finalConfidence: Math.round(best), ids, scores };
}

export function exportFruitsToCsv(records: FruitRecord[]): string {
  const header = [
    "coconut_id",
    "variety",
    "label",
    "age_months",
    "water_ml",
    "meat_mm",
    "mic",
    "environment",
    "date",
    "tap_idx",
    "pred_class",
    "confidence_pct",
    "latency_total_ms",
    "fruit_estimate",
    "fruit_score_pct",
    "source",
  ].join(",");

  const rows: string[] = [header];
  for (const fruit of records) {
    const dateStr = new Date(fruit.createdAt).toLocaleDateString("sv-SE");
    for (const tap of fruit.taps) {
      rows.push(
        [
          fruit.coconutId,
          fruit.variety,
          fruit.groundTruth ?? "",
          fruit.ageMonths ?? "",
          fruit.waterMl ?? "",
          fruit.meatMm ?? "",
          tap.mic,
          fruit.environment,
          dateStr,
          fruit.fromDevice ? "" : String(tap.tapIdx),
          tap.classId,
          String(tap.confidence),
          String(tap.latencyTotalMs),
          fruit.finalClass,
          String(fruit.finalConfidence),
          fruit.fromDevice ? "device" : "web",
        ].join(","),
      );
    }
  }
  return rows.join("\n");
}
