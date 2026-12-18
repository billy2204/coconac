import type { ChipTelemetry, MaturityClass, QualityFlag, TapReading } from "../types";

// Custom 128-bit UUIDs matching ESP32-S3 NimBLE GATT Specification (RQ v3.1)
export const COCO_SERVICE_UUID = "4fafc201-1fb5-459e-8fcc-c5c9c331914b";
export const CHAR_INFERENCE_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a8";
export const CHAR_TELEMETRY_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a9";
export const CHAR_CONTROL_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26aa";
export const CHAR_OTA_CONTROL_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26ab";
export const CHAR_OTA_DATA_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26ac";

export function isWebBluetoothSupported(): boolean {
  return (
    typeof navigator !== "undefined" &&
    !!(navigator as Navigator & { bluetooth?: unknown }).bluetooth
  );
}

export function decodeInferencePacket(view: DataView): TapReading | null {
  // CoCoNac device_info.h v1, little-endian, probabilities in 1/100 percent.
  if (view.byteLength !== 19 || view.getUint8(0) !== 1) return null;
  const numClasses = view.getUint8(3);
  const rawClass = view.getUint8(4);
  if (
    (numClasses !== 2 && numClasses !== 3) ||
    rawClass >= numClasses ||
    view.getUint8(11) > 1 ||
    view.getUint8(12) > 3
  )
    return null;
  const seqId = view.getUint16(1, true);
  const p0 = view.getUint16(5, true) / 100;
  const p1 = view.getUint16(7, true) / 100;
  const p2 = view.getUint16(9, true) / 100;
  const mic = view.getUint8(11) === 1 ? "piezo" : "inmp441";
  const qCode = view.getUint8(12);
  const qualityMap: QualityFlag[] = ["OK", "NO_ONSET", "LOW_SIGNAL", "CLIPPING"];
  const qualityFlag = qualityMap[qCode] ?? "OK";

  const probs = numClasses === 2 ? [p0, p1] : [p0, p1, p2];
  if (
    qualityFlag === "OK" &&
    (Math.abs(probs.reduce((a, b) => a + b, 0) - 100) > 0.021 ||
      probs.some((p) => p > 100) ||
      probs[rawClass] < Math.max(...probs))
  )
    return null;
  const confidence = Math.round(probs[rawClass]);

  let classId: MaturityClass = "uncertain";
  if (qualityFlag === "OK") {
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
  onDisconnect: () => void,
  onInvalidPacket: () => void,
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

  let active = true;
  let infChar: any;
  const notify = (event: Event) => {
    if (!active) return;
    const value = (event.target as EventTarget & { value?: DataView })?.value;
    const tap = value && decodeInferencePacket(value);
    if (tap) onInference(tap);
    else onInvalidPacket();
  };
  function cleanup() {
    active = false;
    device.removeEventListener("gattserverdisconnected", lost);
    infChar?.removeEventListener("characteristicvaluechanged", notify);
  }
  function lost() {
    cleanup();
    onDisconnect();
  }
  function disconnect() {
    cleanup();
    if (device.gatt?.connected) device.gatt.disconnect();
  }
  device.addEventListener("gattserverdisconnected", lost);
  try {
    const server = await device.gatt.connect();
    const service = await server.getPrimaryService(COCO_SERVICE_UUID);
    infChar = await service.getCharacteristic(CHAR_INFERENCE_UUID);
    if (!active) throw new Error("Disconnected");
    infChar.addEventListener("characteristicvaluechanged", notify);
    await infChar.startNotifications();
    if (!active) throw new Error("Disconnected");
    return {
      deviceName: device.name || "CoCoNac",
      disconnect,
      readTelemetry: async () => {
        const tel = await service.getCharacteristic(CHAR_TELEMETRY_UUID);
        const dv: DataView = await tel.readValue();
        if (dv.byteLength < 8) return {};
        return {
          batteryMv: dv.getUint16(0, true),
          batteryPct: dv.getUint8(2),
          arenaUsedBytes: dv.getUint16(3, true) * 16,
          activeMic: dv.getUint8(5) === 1 ? "piezo" : "inmp441",
          numClasses: dv.getUint8(6) === 2 ? 2 : 3,
          selfTestOk: dv.getUint8(7) === 1,
        };
      },
    };
  } catch (error) {
    disconnect();
    throw error;
  }
}
