export type MaturityClass =
  "premature" | "mature" | "overmature" | "immature_or_mature" | "uncertain";

export type QualityFlag = "OK" | "NO_ONSET" | "LOW_SIGNAL" | "CLIPPING";

export interface TapReading {
  seqId: number;
  tapIdx: number;
  classId: MaturityClass;
  confidence: number; // 0..100
  probs: number[];
  mic: "inmp441" | "piezo";
  qualityFlag: QualityFlag;
  latencyDspMs: number;
  latencyInferMs: number;
  latencyTotalMs: number;
  timestamp: string;
}

export interface FruitRecord {
  fromDevice?: boolean;
  id: string;
  coconutId: string;
  taps: TapReading[];
  finalClass: MaturityClass;
  finalConfidence: number;
  createdAt: string;
  variety?: "xiem" | "ta";
  environment?: "indoor" | "field";
  groundTruth?: string;
  ageMonths?: string;
  waterMl?: string;
  meatMm?: string;
}

export interface ChipTelemetry {
  deviceName: string;
  batteryPct: number;
  batteryMv: number;
  arenaUsedBytes: number;
  activeMic: "inmp441" | "piezo";
  numClasses: 2 | 3;
  selfTestOk: boolean;
}

export type DeviceInfo = Partial<ChipTelemetry> & {
  firmware?: string;
  hardware?: string;
  mac?: string;
  build?: number;
  slot?: number;
  ready?: boolean;
  fruitMode?: boolean;
  progress?: string;
  hasOta?: boolean;
};
