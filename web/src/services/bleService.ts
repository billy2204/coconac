import type { DeviceInfo, MaturityClass, QualityFlag, TapReading } from "../types";

// Custom 128-bit UUIDs matching ESP32-S3 NimBLE GATT Specification (RQ v3.1)
export const COCO_SERVICE_UUID = "4fafc201-1fb5-459e-8fcc-c5c9c331914b";
export const CHAR_INFERENCE_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a8";
export const CHAR_TELEMETRY_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26a9";
export const CHAR_CONTROL_UUID = "beb5483e-36e1-4688-b7f5-ea07361b26aa";
import {
  OTA,
  STATUS,
  UPLOAD,
  confirmed,
  decodeStatus,
  downloadPackage,
  isNewer,
  transfer,
  wait,
  type Board,
  type Progress,
  type Release,
} from "./firmware.ts";
const DISPLAY = "93fc2200-77c9-4ed8-929b-0043434e4143";
const PROGRESS = DISPLAY.replace("2200", "2201");
const DIS = 0x180a,
  BAS = 0x180f;
const NUS = "6e400001-b5a3-f393-e0a9-e50e24dcca9e";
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
  disconnect: () => void;
  update: (release: Release, onProgress: Progress) => Promise<void>;
  language: (mode: "VI" | "EN" | "BI") => Promise<void>;
  requestRollback: () => Promise<void>;
  info: DeviceInfo;
}
export function decodeTelemetry(dv: DataView): DeviceInfo {
  if (dv.byteLength !== 8) return {};
  const mv = dv.getUint16(0, true);
  return {
    batteryMv: mv || undefined,
    batteryPct: mv && dv.getUint8(2) <= 100 ? dv.getUint8(2) : undefined,
    arenaUsedBytes: dv.getUint16(3, true) * 16,
    activeMic: dv.getUint8(5) === 1 ? "piezo" : "inmp441",
    numClasses: dv.getUint8(6) === 2 ? 2 : 3,
    selfTestOk: dv.getUint8(7) === 1,
  };
}
const text = (dv: DataView) => new TextDecoder().decode(dv).replace(/\0+$/, "").trim();
const optional = async <T>(request: () => Promise<T>) => {
  try {
    return await request();
  } catch {
    return undefined;
  }
};
export async function connectCoCoBle(
  onInference: (reading: TapReading, fruit: boolean) => void,
  onDisconnect: () => void,
  onInvalidPacket: () => void,
  onInfo: (info: DeviceInfo) => void,
): Promise<BleConnectionHandle> {
  if (!isWebBluetoothSupported()) throw Error("WEB_BLE_UNSUPPORTED");
  const device = await (navigator as any).bluetooth.requestDevice({
    filters: [{ services: [COCO_SERVICE_UUID] }, { namePrefix: "CoCo" }],
    optionalServices: [COCO_SERVICE_UUID, DIS, BAS, DISPLAY, OTA, NUS],
  });
  let active = true,
    flashing = false;
  let board: Board | undefined;
  let status: any, upload: any, ctrl: any, tel: any, rollbackRx: any, rollbackTx: any;
  let info: DeviceInfo = {};
  const listeners: Array<() => void> = [];
  function publish(patch: DeviceInfo) {
    info = { ...info, ...patch };
    if (active) onInfo(info);
  }
  async function watch(ch: any, fn: (dv: DataView) => void) {
    const handler = (e: any) => {
      if (active && !flashing && e.target.value) fn(e.target.value);
    };
    ch.addEventListener("characteristicvaluechanged", handler);
    listeners.push(() => ch.removeEventListener("characteristicvaluechanged", handler));
    await ch.startNotifications();
  }
  function detach() {
    for (const remove of listeners.splice(0)) remove();
  }
  function lost() {
    detach();
    if (active && !flashing) {
      disconnect();
      onDisconnect();
    }
  }
  function disconnect() {
    active = false;
    detach();
    device.removeEventListener("gattserverdisconnected", lost);
    if (device.gatt?.connected) device.gatt.disconnect();
  }
  async function bind() {
    detach();
    const server = await device.gatt.connect();
    const primary = await server.getPrimaryService(COCO_SERVICE_UUID);
    const dis = await optional<any>(() => server.getPrimaryService(DIS));
    const field = (uuid: number) =>
      optional(async () => text(await (await dis.getCharacteristic(uuid)).readValue()));
    const firmware = await field(0x2a26),
      hardware = await field(0x2a27),
      serial = await field(0x2a25);
    const ota = await optional<any>(() => server.getPrimaryService(OTA));
    const nus = await optional<any>(() => server.getPrimaryService(NUS));
    rollbackRx = await optional(() => nus.getCharacteristic("6e400002-b5a3-f393-e0a9-e50e24dcca9e"));
    rollbackTx = await optional(() => nus.getCharacteristic("6e400003-b5a3-f393-e0a9-e50e24dcca9e"));
    status = await optional(() => ota.getCharacteristic(STATUS));
    upload = await optional(() => ota.getCharacteristic(UPLOAD));
    board = await optional(async () => decodeStatus(await status.readValue()));
    const display = await optional<any>(() => server.getPrimaryService(DISPLAY));
    const progress = await optional<any>(() => display.getCharacteristic(PROGRESS));
    info = {
      deviceName: device.name || "CoCoNac",
      hardware,
      firmware,
      mac: board?.mac || serial,
      build: board?.build,
      slot: board?.slot,
      ready: board?.healthy,
      fruitMode: !!display || (board?.build ?? 0) >= 2026121807,
      hasOta: !!(
        board &&
        upload &&
        firmware &&
        hardware &&
        (!serial || serial.toUpperCase() === board.mac)
      ),
    };
    ctrl = await optional(() => primary.getCharacteristic(CHAR_CONTROL_UUID));
    tel = await optional(() => primary.getCharacteristic(CHAR_TELEMETRY_UUID));
    if (tel) {
      info = { ...info, ...(await optional(async () => decodeTelemetry(await tel.readValue()))) };
      await optional(() => watch(tel, (dv) => publish(decodeTelemetry(dv))));
    }
    if (info.batteryPct == null) {
      const battery = await optional<any>(async () =>
        (await server.getPrimaryService(BAS)).getCharacteristic(0x2a19),
      );
      if (battery) {
        const read = (dv: DataView) =>
          dv.byteLength === 1 && dv.getUint8(0) <= 100 ? dv.getUint8(0) : undefined;
        info.batteryPct = await optional(async () => read(await battery.readValue()));
        await optional(() => watch(battery, (dv) => publish({ batteryPct: read(dv) })));
      }
    }
    if (progress) {
      info.progress = await optional(async () => text(await progress.readValue()));
      await optional(() => watch(progress, (dv) => publish({ progress: text(dv) })));
    }
    const inference = await primary.getCharacteristic(CHAR_INFERENCE_UUID);
    await watch(inference, (dv) => {
      const reading = decodeInferencePacket(dv);
      if (reading) onInference(reading, !!info.fruitMode);
      else onInvalidPacket();
    });
    if (!active || !device.gatt.connected) throw Error("Mất kết nối Bluetooth.");
  }
  async function update(r: Release, onProgress: Progress) {
    const old = board;
    if (
      !active ||
      flashing ||
      !old ||
      !info.hasOta ||
      !info.firmware ||
      info.hardware !== r.hardware ||
      !isNewer(r, info.firmware, old.build)
    )
      throw Error("Bản cập nhật không phù hợp với máy.");
    flashing = true;
    let started = false;
    try {
      onProgress("download", 0);
      const data = await downloadPackage(r);
      const fresh = decodeTelemetry(await tel.readValue());
      if (
        !fresh.selfTestOk ||
        fresh.batteryPct == null ||
        fresh.batteryPct < 30 ||
        (fresh.batteryMv ?? 0) > 8400
      )
        throw Error("Kiểm tra nguồn và sạc pin đến ít nhất 30% trước khi cập nhật.");
      if (!active || !device.gatt.connected || /[0-9]\/[57]/.test(info.progress ?? ""))
        throw Error("Đang đo hoặc mất kết nối. Hãy thử lại khi máy sẵn sàng.");
      started = true;
      await transfer(status, upload, data, old, onProgress);
      // The final offset only acknowledges staging in PSRAM. Verify the new boot separately.
      for (let i = 0; i < 70 && device.gatt.connected; i++) {
        await wait(500);
        if (!device.gatt.connected) break;
        const state = await optional(async () => decodeStatus(await status.readValue()));
        if (state?.phase === 0 && state.error)
          throw Error("Máy báo lỗi ghi firmware (" + state.error + ").");
      }
      if (device.gatt.connected)
        throw Error("Chưa xác nhận khởi động lại. Kết nối lại để kiểm tra.");
      for (let i = 0; i < 7 && active; i++) {
        await wait(i === 0 ? 4500 : 2200);
        try {
          await bind();
        } catch {
          continue;
        }
        if (board && confirmed(old, board, r, info.firmware ?? "")) {
          publish({});
          return;
        }
        if (board?.healthy) break;
      }
      throw Error("Chưa xác nhận phiên bản mới. Kết nối lại để kiểm tra.");
    } catch (err) {
      if (started || !device.gatt.connected) {
        disconnect();
        onDisconnect();
      }
      throw err;
    } finally {
      flashing = false;
    }
  }
  device.addEventListener("gattserverdisconnected", lost);
  try {
    await bind();
    return {
      disconnect,
      update,
      get info() {
        return info;
      },
      async language(mode) {
        if (!active || flashing || !ctrl) throw Error("Không thể đổi ngôn ngữ.");
        const bytes = new TextEncoder().encode("LANG:" + mode);
        await (ctrl.writeValueWithResponse ?? ctrl.writeValue).call(ctrl, bytes);
      },
      async requestRollback() {
        if (!active || flashing || !rollbackRx || !rollbackTx) throw Error("Rollback unavailable.");
        await rollbackTx.startNotifications();
        let listener: (event: any) => void = () => {};
        const reply = new Promise<string>((resolve, reject) => {
          const timer = window.setTimeout(() => {
            rollbackTx.removeEventListener("characteristicvaluechanged", listener);
            reject(Error("Rollback timed out."));
          }, 5000);
          listener = (event: any) => {
            clearTimeout(timer);
            rollbackTx.removeEventListener("characteristicvaluechanged", listener);
            resolve(text(event.target.value));
          };
          rollbackTx.addEventListener("characteristicvaluechanged", listener);
        });
        await (rollbackRx.writeValueWithResponse ?? rollbackRx.writeValue).call(rollbackRx, new TextEncoder().encode("ROLLBACK"));
        if (await reply !== "PRESS BOOT 20s") throw Error("No verified previous firmware is available.");
      },
    };
  } catch (e) {
    disconnect();
    throw e;
  }
}
