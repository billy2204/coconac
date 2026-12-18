export type MaturityClass =
  | "premature"
  | "mature"
  | "overmature"
  | "immature_or_mature"
  | "uncertain";

export type QualityFlag = "OK" | "NO_ONSET" | "LOW_SIGNAL" | "CLIPPING";

export type ActiveTab = "measure" | "history" | "device";

export type ConnectionStatus =
  | "disconnected"
  | "scanning"
  | "connected"
  | "reconnecting"
  | "demo";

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
  id: string;
  coconutId: string;
  taps: TapReading[];
  finalClass: MaturityClass;
  finalConfidence: number;
  createdAt: string;
  variety: "xiem" | "ta";
  environment: "indoor" | "field";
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
  arenaLimitBytes: number;
  freeHeapKb: number;
  freePsramKb: number;
  activeMic: "inmp441" | "piezo";
  fwVersion: string;
  modelVersion: string;
  hwRev: string;
  numClasses: 2 | 3;
  bufferedCount: number;
}

export type OtaPhase =
  | "idle"
  | "ready"
  | "blocked_battery"
  | "downloading"
  | "transferring"
  | "rebooting"
  | "success"
  | "interrupted"
  | "cancelled";

export interface OtaState {
  available: boolean;
  latestVersion: string;
  releaseNotes: string[];
  phase: OtaPhase;
  progress: number;
  etaSec: number;
  preCached: boolean;
}
