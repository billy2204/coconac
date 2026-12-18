import type {
  FruitRecord,
  MaturityClass,
  QualityFlag,
  TapReading,
} from "../types";

export interface ClassMeta {
  title: string;
  shortTitle: string;
  desc: string;
  barColor: string;
  cardClass: "premature" | "mature" | "overmature" | "uncertain" | "warning";
}

export const CLASS_META: Record<MaturityClass, ClassMeta> = {
  premature: {
    title: "DỪA NON",
    shortTitle: "Non",
    desc: "Nhiều nước, cơm mỏng",
    barColor: "#123d65",
    cardClass: "premature",
  },
  mature: {
    title: "DỪA VỪA",
    shortTitle: "Vừa",
    desc: "Cơm dày, đúng độ thu hoạch",
    barColor: "#165632",
    cardClass: "mature",
  },
  overmature: {
    title: "DỪA GIÀ",
    shortTitle: "Già",
    desc: "Cơm cứng, thích hợp nạo hoặc ép dầu",
    barColor: "#633900",
    cardClass: "overmature",
  },
  immature_or_mature: {
    title: "CHƯA GIÀ",
    shortTitle: "Chưa già",
    desc: "Dừa non hoặc dừa vừa (chế độ 2 loại)",
    barColor: "#165632",
    cardClass: "mature",
  },
  uncertain: {
    title: "CHƯA RÕ",
    shortTitle: "Chưa rõ",
    desc: "Độ chắc chắn thấp, hãy gõ thêm 1-2 lần",
    barColor: "#363e37",
    cardClass: "uncertain",
  },
};

export function confidenceLabel(pct: number): string {
  if (pct >= 80) return `Rất chắc · ${pct}%`;
  if (pct >= 60) return `Khá chắc · ${pct}%`;
  return `Chưa rõ · ${pct}%`;
}

export function qualityWarningText(flag: QualityFlag): string {
  switch (flag) {
    case "NO_ONSET":
      return "Chưa nghe rõ tiếng gõ — đặt máy sát vỏ dừa 3–5 cm rồi gõ lại";
    case "LOW_SIGNAL":
      return "Tiếng gõ hơi nhỏ — giữ máy sát vỏ dừa và bấm gõ lại";
    case "CLIPPING":
      return "Âm thanh bị rè hoặc quá lớn — thử gõ lại ở chỗ ít ồn hơn";
    default:
      return "";
  }
}

export function aggregateFruit(taps: TapReading[]): {
  finalClass: MaturityClass;
  finalConfidence: number;
  validCount: number;
} {
  const valid = taps.filter(
    (t) => t.qualityFlag === "OK" && t.classId !== "uncertain"
  );
  if (valid.length === 0) {
    return { finalClass: "uncertain", finalConfidence: 0, validCount: 0 };
  }

  const counts = new Map<MaturityClass, { n: number; sumConf: number }>();
  for (const t of valid) {
    const cur = counts.get(t.classId) ?? { n: 0, sumConf: 0 };
    cur.n += 1;
    cur.sumConf += t.confidence;
    counts.set(t.classId, cur);
  }

  let bestClass: MaturityClass = valid[valid.length - 1].classId;
  let bestScore = -1;
  let bestAvg = 0;

  for (const [cls, stat] of counts.entries()) {
    const avg = stat.sumConf / stat.n;
    const score = stat.n * 1000 + avg;
    if (score > bestScore) {
      bestScore = score;
      bestClass = cls;
      bestAvg = avg;
    }
  }

  return {
    finalClass: bestClass,
    finalConfidence: Math.round(bestAvg),
    validCount: valid.length,
  };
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
  ].join(",");

  const rows: string[] = [header];
  const labelMap: Record<MaturityClass, string> = {
    premature: "0",
    mature: "1",
    overmature: "2",
    immature_or_mature: "0",
    uncertain: "",
  };

  for (const fruit of records) {
    const dateStr = fruit.createdAt.slice(0, 10);
    for (const tap of fruit.taps) {
      rows.push(
        [
          fruit.coconutId,
          fruit.variety,
          fruit.groundTruth ?? labelMap[fruit.finalClass],
          fruit.ageMonths ?? "",
          fruit.waterMl ?? "",
          fruit.meatMm ?? "",
          tap.mic,
          fruit.environment,
          dateStr,
          String(tap.tapIdx),
          tap.classId,
          String(tap.confidence),
          String(tap.latencyTotalMs),
        ].join(",")
      );
    }
  }
  return rows.join("\n");
}
