import type { ChipTelemetry, MaturityClass, QualityFlag, TapReading } from "../types";

// Custom 128-bit UUIDs matching ESP32-S3 NimBLE GATT Specification (RQ v3.1)
export const COCO_SERVICE_UUID = "4fafc201-1fb5-459e-8fcc-c5c9c331914b";
export const CHAR_INFERENCE_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a8";
export const CHAR_TELEMETRY_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a9";
export const CHAR_CONTROL_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26aa";
export const CHAR_OTA_CONTROL_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26ab";
export const CHAR_OTA_DATA_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26ac";

export function isWebBluetoothSupported(): boolean {
  return typeof navigator !== "undefined" && "bluetooth" in navigator;
}

export function isIosDevice(): boolean {
  if (typeof navigator === "undefined") return false;
  return (
    /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)
  );
}

export function decodeInferencePacket(
  view: DataView,
  seqFallback: number
): TapReading {
  // Compact binary packet (little-endian):
  // [0] proto_ver (u8), [1..2] seq_id (u16), [3] num_classes (u8),
  // [4] pred_class (u8), [5..6] p0 (u16 0..10000), [7..8] p1, [9..10] p2,
  // [11] mic_id (0=inmp441,1=piezo), [12] quality_flag (0=OK,1=NO_ONSET,2=LOW,3=CLIP),
  // [13..14] dsp_ms (u16), [15..16] infer_ms (u16), [17..18] total_ms (u16)
  if (view.byteLength < 19) {
    return {
      seqId: seqFallback,
      tapIdx: seqFallback,
      classId: "uncertain",
      confidence: 0,
      probs: [0, 0, 0],
      mic: "inmp441",
      qualityFlag: "LOW_SIGNAL",
      latencyDspMs: 0,
      latencyInferMs: 0,
      latencyTotalMs: 0,
      timestamp: new Date().toLocaleTimeString("vi-VN", {
        hour: "2-digit",
        minute: "2-digit",
      }),
    };
  }

  const seqId = view.getUint16(1, true);
  const numClasses = view.getUint8(3) === 2 ? 2 : 3;
  const rawClass = view.getUint8(4);
  const p0 = view.getUint16(5, true) / 100;
  const p1 = view.getUint16(7, true) / 100;
  const p2 = view.getUint16(9, true) / 100;
  const mic = view.getUint8(11) === 1 ? "piezo" : "inmp441";
  const qCode = view.getUint8(12);
  const qualityMap: QualityFlag[] = ["OK", "NO_ONSET", "LOW_SIGNAL", "CLIPPING"];
  const qualityFlag = qualityMap[qCode] ?? "OK";

  const probs = numClasses === 2 ? [p0, p1] : [p0, p1, p2];
  const confidence = Math.round(Math.max(...probs));

  let classId: MaturityClass = "uncertain";
  if (qualityFlag === "OK" && confidence >= 60) {
    if (numClasses === 2) {
      classId = rawClass === 1 ? "overmature" : "immature_or_mature";
    } else {
      const classes: MaturityClass[] = ["premature", "mature", "overmature"];
      classId = classes[rawClass] ?? "uncertain";
    }
  }

  return {
    seqId,
    tapIdx: seqId,
    classId,
    confidence,
    probs,
    mic,
    qualityFlag,
    latencyDspMs: view.getUint16(13, true),
    latencyInferMs: view.getUint16(15, true),
    latencyTotalMs: view.getUint16(17, true),
    timestamp: new Date().toLocaleTimeString("vi-VN", {
      hour: "2-digit",
      minute: "2-digit",
    }),
  };
}

export interface BleConnectionHandle {
  deviceName: string;
  disconnect: () => void;
  readTelemetry: () => Promise<Partial<ChipTelemetry>>;
}

export async function connectCoCoBle(
  onInference: (reading: TapReading) => void,
  onDisconnect: () => void
): Promise<BleConnectionHandle> {
  if (!isWebBluetoothSupported()) {
    throw new Error("WEB_BLE_UNSUPPORTED");
  }

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const nav = navigator as any;
  const device = await nav.bluetooth.requestDevice({
    filters: [{ services: [COCO_SERVICE_UUID] }, { namePrefix: "CoCo" }],
    optionalServices: [COCO_SERVICE_UUID],
  });

  device.addEventListener("gattserverdisconnected", onDisconnect);
  const server = await device.gatt.connect();
  const service = await server.getPrimaryService(COCO_SERVICE_UUID);

  const infChar = await service.getCharacteristic(CHAR_INFERENCE_UUID);
  await infChar.startNotifications();
  let seqCounter = 1;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  infChar.addEventListener("characteristicvaluechanged", (event: any) => {
    const val: DataView | undefined = event?.target?.value;
    if (val) {
      onInference(decodeInferencePacket(val, seqCounter++));
    }
  });

  let telChar: any = null;
  try {
    telChar = await service.getCharacteristic(CHAR_TELEMETRY_UUID);
  } catch {
    telChar = null;
  }

  return {
    deviceName: device.name || "Máy đo CoCo",
    disconnect: () => {
      if (device.gatt?.connected) {
        device.gatt.disconnect();
      }
    },
    readTelemetry: async () => {
      if (!telChar) return {};
      const dv: DataView = await telChar.readValue();
      if (dv.byteLength < 8) return {};
      return {
        batteryMv: dv.getUint16(0, true),
        batteryPct: dv.getUint8(2),
        arenaUsedBytes: dv.getUint16(3, true) * 16,
        activeMic: dv.getUint8(5) === 1 ? "piezo" : "inmp441",
        numClasses: dv.getUint8(6) === 2 ? 2 : 3,
      };
    },
  };
}
