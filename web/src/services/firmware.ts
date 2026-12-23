export const OTA = "93fc2100-77c9-4ed8-929b-0043434e4143";
export const STATUS = OTA.replace("2100", "2101");
export const UPLOAD = OTA.replace("2100", "2102");
export const MANIFEST = "/firmware/manifest.json";
const SLOT = 3 * 1024 * 1024;
const KEY =
  "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEvd3iyT/0p6OTLg20epDZKrRyS0CBJ1aY92KesdkHnOMARyi2bnU10nUhi2YqdKnt0FAHTM7cpA4Msd+Ur0DNSQ==";
export interface Release {
  schema: number;
  product: string;
  hardware: string;
  version: string;
  build: number;
  format: string;
  size: number;
  sha256: string;
  url: string;
  notes: string;
}
const VERSION = /^(0|[1-9]\d{0,5})(\.(0|[1-9]\d{0,5})){2}$/;
function semver(version: string) {
  if (!VERSION.test(version)) throw Error("Phiên bản không hợp lệ.");
  return version.split(".").map(Number);
}
export function validateRelease(r: Release) {
  if (
    !r ||
    r.schema !== 1 ||
    r.product !== "CoCoNac" ||
    r.hardware !== "ESP32-S3 N16R8" ||
    r.format !== "COCOS3V1" ||
    !Number.isInteger(r.build) ||
    r.build <= 0 ||
    r.build > 0xffffffff ||
    !Number.isInteger(r.size) ||
    r.size < 65536 + 128 ||
    r.size > SLOT + 128 ||
    !/^[a-f0-9]{64}$/.test(r.sha256) ||
    typeof r.notes !== "string" ||
    typeof r.version !== "string" ||
    r.url !== "/firmware/CoCoNac-" + r.version + "-" + r.build + ".ota.bin"
  )
    throw Error("Thông tin bản cập nhật không hợp lệ.");
  semver(r.version);
  return r;
}
export function isNewer(r: Release, version: string, build: number) {
  if (!VERSION.test(version) || !VERSION.test(r.version)) return false;
  const local = semver(version),
    latest = semver(r.version);
  const delta = latest.map((n, i) => n - local[i]).find((n) => n !== 0) ?? 0;
  return delta >= 0 && r.build > build;
}
export async function latestRelease() {
  const res = await fetch(MANIFEST, {
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(12000),
  });
  if (!res.ok) throw Error("Không tải được danh sách cập nhật.");
  return validateRelease(await res.json());
}
function hex(bytes: Uint8Array, separator = "") {
  return Array.from(bytes, (x) => x.toString(16).padStart(2, "0")).join(separator);
}
async function hash(bytes: Uint8Array) {
  return hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new Uint8Array(bytes))));
}
// The ESP32 signature uses ASN.1 DER. WebCrypto consumes a pair of 32-byte integers.
function webSignature(der: Uint8Array) {
  const out = new Uint8Array(64);
  if (der[0] !== 48 || der[1] !== der.length - 2) throw Error("Chữ ký không hợp lệ.");
  let p = 2;
  for (const start of [0, 32]) {
    if (der[p++] !== 2) throw Error("Chữ ký không hợp lệ.");
    const n = der[p++];
    if (
      !n ||
      n > 33 ||
      p + n > der.length ||
      der[p] >= 128 ||
      (n > 1 && der[p] === 0 && der[p + 1] < 128)
    )
      throw Error("Chữ ký không hợp lệ.");
    const part = der.slice(p + (n === 33 ? 1 : 0), p + n);
    out.set(part, start + 32 - part.length);
    p += n;
  }
  if (p !== der.length) throw Error("Chữ ký không hợp lệ.");
  return out;
}
export async function verifyPackage(r: Release, buf: ArrayBuffer) {
  validateRelease(r);
  const data = new Uint8Array(buf),
    view = new DataView(buf);
  if (data.length !== r.size || (await hash(data)) !== r.sha256)
    throw Error("Gói tải về sai kích thước hoặc SHA-256.");
  const n = data[48];
  if (
    new TextDecoder().decode(data.slice(0, 8)) !== r.format ||
    view.getUint32(8, true) !== r.build ||
    view.getUint32(12, true) !== data.length - 128 ||
    n < 8 ||
    n > 72 ||
    data.slice(49 + n, 128).some(Boolean) ||
    data[128] !== 0xe9 ||
    view.getUint16(140, true) !== 9 ||
    data[151] !== 1 ||
    hex(data.slice(16, 48)) !== (await hash(data.subarray(128)))
  )
    throw Error("Gói không khớp firmware ESP32-S3.");
  const key = await crypto.subtle.importKey(
    "spki",
    Uint8Array.from(atob(KEY), (c) => c.charCodeAt(0)),
    { name: "ECDSA", namedCurve: "P-256" },
    false,
    ["verify"],
  );
  if (
    !(await crypto.subtle.verify(
      { name: "ECDSA", hash: "SHA-256" },
      key,
      webSignature(data.slice(49, 49 + n)),
      data.slice(0, 48),
    ))
  )
    throw Error("Chữ ký firmware không hợp lệ.");
  const tag = new TextEncoder().encode(r.version + "\0");
  if (
    !data.subarray(128).some((b, i) => b === tag[0] && tag.every((x, j) => data[128 + i + j] === x))
  )
    throw Error("Phiên bản không khớp gói cập nhật.");
  return data;
}
export async function downloadPackage(r: Release) {
  validateRelease(r);
  const res = await fetch(r.url, {
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(45000),
  });
  if (!res.ok) throw Error("Không tải được firmware.");
  return verifyPackage(r, await res.arrayBuffer());
}

export function decodeStatus(v: DataView) {
  if (v.byteLength !== 24 || v.getUint8(0) !== 1 || v.getUint8(1) > 6 || v.getUint8(22) > 1)
    throw Error("Trạng thái OTA không hợp lệ.");
  return {
    phase: v.getUint8(1),
    error: v.getUint8(2),
    healthy: v.getUint8(3) === 1 && !v.getUint8(23),
    build: v.getUint32(4, true),
    received: v.getUint32(8, true),
    total: v.getUint32(12, true),
    mac: hex(new Uint8Array(v.buffer, v.byteOffset + 16, 6), ":").toUpperCase(),
    slot: v.getUint8(22),
  };
}
export type Board = ReturnType<typeof decodeStatus>;
export type Progress = (phase: "download" | "send" | "reboot", percent: number) => void;
export const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
type Channel = {
  readValue(): Promise<DataView>;
  writeValueWithResponse?(data: Uint8Array): Promise<void>;
  writeValueWithoutResponse?(data: Uint8Array): Promise<void>;
  writeValue(data: Uint8Array): Promise<void>;
};
export function confirmed(old: Board, fresh: Board, r: Release, version: string) {
  return (
    fresh.mac === old.mac &&
    fresh.build === r.build &&
    fresh.slot !== old.slot &&
    fresh.healthy &&
    fresh.phase === 0 &&
    !fresh.error &&
    version === r.version
  );
}

// 93fc2102 accepts a little-endian offset followed by at most 240 bytes.
// Resume each burst at the offset actually acknowledged by the ESP32.
export async function transfer(
  status: Pick<Channel, "readValue">,
  upload: Channel,
  data: Uint8Array,
  old: Board,
  progress: Progress,
) {
  async function read() {
    const s = decodeStatus(await status.readValue());
    if (!s.healthy || s.mac !== old.mac || s.build !== old.build || s.slot !== old.slot)
      throw Error("Thiết bị hoặc phiên bản đã thay đổi.");
    return s;
  }
  const initial = await read();
  if (
    initial.phase !== 0 ||
    new DataView(data.buffer, data.byteOffset).getUint32(8, true) <= initial.build
  )
    throw Error("Máy đang bận hoặc đã có phiên bản mới hơn.");
  // Match Mac ble_update.py: 240-byte payload chunks in 32-packet unacknowledged bursts,
  // bounded by one STATUS read per burst, with graceful step-down if adapter MTU is smaller.
  const steps = [240, 180, 120, 16];
  let stepIdx = 0;
  let chunk = steps[stepIdx];
  async function send(offset: number, end: number, ack: boolean) {
    const packet = new Uint8Array(4 + end - offset);
    new DataView(packet.buffer).setUint32(0, offset, true);
    packet.set(data.subarray(offset, end), 4);
    const write =
      (!ack && upload.writeValueWithoutResponse) ||
      upload.writeValueWithResponse ||
      upload.writeValue;
    await write.call(upload, packet);
  }
  try {
    await send(0, 128, true);
  } catch (e) {
    if ((await read()).received !== 0) throw e;
    stepIdx = steps.length - 1;
    chunk = 16;
    for (let i = 0; i < 128; i += 16) await send(i, i + 16, true);
  }
  const deadline = Date.now() + 10000;
  let s = await read();
  while (s.phase === 1 || s.phase === 2) {
    if (Date.now() > deadline) throw Error("Máy chưa xác nhận chữ ký.");
    await wait(100);
    s = await read();
  }
  if (s.phase !== 3 || s.total !== data.length || s.received !== 128)
    throw Error(
      s.error === 2
        ? "Đang đo dừa. Hãy chờ hết lượt."
        : "Máy từ chối gói cập nhật (" + s.error + ").",
    );
  let offset = 128,
    stalls = 0,
    previous = -1;
  while (offset < data.length) {
    const end = Math.min(offset + chunk * 32, data.length);
    try {
      let sentInBurst = 0;
      for (let i = offset; i < end; i += chunk) {
        await send(i, Math.min(i + chunk, end), false);
        if (++sentInBurst % 6 === 0) await wait(6);
      }
    } catch (e) {
      if (stepIdx >= steps.length - 1) throw e;
      chunk = steps[++stepIdx];
    }
    s = await read();
    if (
      s.phase < 3 ||
      s.error ||
      s.total !== data.length ||
      s.received < offset ||
      s.received > end
    )
      throw Error("Máy dừng nhận firmware (" + s.error + ").");
    if (s.received === offset) {
      if (++stalls > 6) throw Error("Máy không xác nhận dữ liệu.");
      if (stalls >= 2 && stepIdx < steps.length - 1) chunk = steps[++stepIdx];
    } else stalls = 0;
    offset = s.received;
    const pct = Math.min(99, Math.floor((100 * offset) / data.length));
    if (pct !== previous) progress("send", pct);
    previous = pct;
  }
  progress("reboot", 100);
}
