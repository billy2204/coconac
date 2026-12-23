import { acceptedId, activeFruit, fruitProgress } from "./fruitId";
import { useLocale } from "./Locale";
import { useEffect, useRef, useState } from "react";
import {
  connectCoCoBle,
  isWebBluetoothSupported,
  type BleConnectionHandle,
} from "./services/bleService";
import type { DeviceInfo, FruitRecord, MaturityClass, TapReading } from "./types";
import { aggregateFruit, CLASS_META, exportFruitsToCsv, qualityWarningText } from "./utils/coconut";
import { emptySession, IDLE_MS, receive, type Session } from "./session";
import { DevicePanel } from "./DevicePanel";
import { latestRelease, type Release } from "./services/firmware";
import { Icon } from "./Icon";

const STORE = "coconac_ble_history_v2";
const title: Record<MaturityClass, string> = {
  premature: "Dừa non",
  mature: "Dừa vừa",
  overmature: "Dừa già",
  immature_or_mature: "Chưa già",
  uncertain: "Chưa rõ",
};
const code = (n: number) => "BT-" + String(n).padStart(3, "0");
function loadHistory(key = STORE): FruitRecord[] {
  try {
    const raw = localStorage.getItem(key);
    if (raw) {
      const rows = JSON.parse(raw);
      if (Array.isArray(rows))
        return rows.filter((r) => r?.taps?.length && !r.id?.startsWith("seed-"));
    }
    // v1 mixed real records and demo taps. Keep old records separate.
    return [];
  } catch {
    return [];
  }
}
function download(rows: FruitRecord[], name = "CoCoNac.csv") {
  const url = URL.createObjectURL(
    new Blob(["\uFEFF", exportFruitsToCsv(rows)], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Scores({ taps }: { taps: TapReading[] }) {
  const { t } = useLocale();
  const { ids, scores } = aggregateFruit(taps);
  return (
    <div className="scores">
      {ids.map((id, i) => (
        <div key={id} className={id}>
          <span>
            <i />
            {t(title[id])}
          </span>
          <div className="rail">
          <div style={{ width: Math.min(99, scores[i]) + "%" }} />
          </div>
          <b>{taps.length ? Math.min(99, Math.round(scores[i])) + "%" : "—"}</b>
        </div>
      ))}
    </div>
  );
}

function RecordRow({
  row,
  change,
}: {
  row: FruitRecord;
  change: (data: Partial<FruitRecord>) => void;
}) {
  const { locale, t } = useLocale();
  const date = new Date(row.createdAt);
  return (
    <details>
      <summary>
        <b>{row.coconutId}</b>
        <time>
          {date.toLocaleString(locale === "vi" ? "vi-VN" : "en-GB", {
            hour: "2-digit",
            minute: "2-digit",
            day: "2-digit",
            month: "2-digit",
          })}
        </time>
        <span className={row.finalClass}>
          <i />
          {t(title[row.finalClass])}
        </span>
        <b>{row.finalClass === "uncertain" ? "—" : Math.min(99, row.finalConfidence) + "%"}</b>
        <Icon name="arrow" size={16} />
      </summary>
      <section className="detail">
        <b>
          {row.fromDevice
            ? t("Kết quả từ máy")
            : row.taps.length +
              (locale === "vi" ? " cú gõ" : row.taps.length === 1 ? " tap" : " taps")}{" "}
          · {date.toLocaleDateString(locale === "vi" ? "vi-VN" : "en-GB")}
        </b>
        <Scores taps={row.taps} />
        <div className="fields">
          <label>
            {t("Giống dừa")}
            <select
              value={row.variety ?? ""}
              onChange={(e) =>
                change({ variety: (e.target.value as FruitRecord["variety"]) || undefined })
              }
            >
              <option value="">{t("Chưa chọn")}</option>
              <option value="xiem">Xiêm</option>
              <option value="ta">Ta</option>
            </select>
          </label>
          <label>
            {t("Môi trường")}
            <select
              value={row.environment ?? ""}
              onChange={(e) =>
                change({ environment: (e.target.value as FruitRecord["environment"]) || undefined })
              }
            >
              <option value="">{t("Chưa chọn")}</option>
              <option value="field">{t("Ngoài vườn")}</option>
              <option value="indoor">{t("Trong nhà")}</option>
            </select>
          </label>
          <label>
            {t("Sau khi bổ")}
            <select
              value={row.groundTruth ?? ""}
              onChange={(e) => change({ groundTruth: e.target.value })}
            >
              <option value="">{t("Chưa rõ")}</option>
              <option value="0">{t("Non")}</option>
              <option value="1">{t("Vừa")}</option>
              <option value="2">{t("Già")}</option>
            </select>
          </label>
        </div>
      </section>
    </details>
  );
}

export default function App() {
  const { locale, setLocale, t } = useLocale();
  const [history, setHistory] = useState(() => loadHistory());
  const [legacy] = useState(() => loadHistory("coco_fruit_history_v1"));
  const [savingError, setSavingError] = useState(false);
  const [session, setSession] = useState(emptySession);
  const [scanning, setScanning] = useState(false);
  const [device, setDevice] = useState<DeviceInfo | null>(null);
  const [release, setRelease] = useState<Release | null>(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [percent, setPercent] = useState(0);
  const request = useRef(0);
  const [message, setMessage] = useState("");
  const [panel, setPanel] = useState<"help" | "history" | "clear">("help");
  const dialog = useRef<HTMLDialogElement>(null);
  const handle = useRef<BleConnectionHandle | null>(null);
  const connecting = useRef(false);
  const current = useRef<Session>(emptySession);
  const timer = useRef<number>();
  const generation = useRef(0);
  const { taps, result } = session;
  const lastFruit = useRef(0);
  const active = activeFruit(device?.progress, lastFruit.current);
  const count = device?.fruitMode ? active.count : taps.length;
  const target = device?.fruitMode ? active.target : count > 5 || (count === 5 && !result) ? 7 : 5;
  const done = result && result.finalClass !== "uncertain";
  const connected = !!device;

  useEffect(() => {
    try {
      localStorage.setItem(STORE, JSON.stringify(history));
      setSavingError(false);
    } catch {
      setSavingError(true);
    }
  }, [history]);
  useEffect(
    () => () => {
      generation.current++;
      clearTimeout(timer.current);
      handle.current?.disconnect();
    },
    [],
  );

  function update(next: Session, warning = "") {
    clearTimeout(timer.current);
    current.current = next;
    setSession(next);
    setMessage(warning);
  }
  async function checkRelease() {
    const key = ++request.current;
    setChecking(true);
    try {
      const next = await latestRelease();
      if (key === request.current) setRelease(next);
    } catch {
      if (key === request.current) setRelease(null);
    } finally {
      if (key === request.current) setChecking(false);
    }
  }
  async function install() {
    const ble = handle.current;
    if (!ble || !release || busy) return;
    setBusy(true);
    setPercent(0);
    setNotice("Đang tải và xác minh firmware…");
    const prevent = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener("beforeunload", prevent);
    const lock = await navigator.wakeLock?.request("screen").catch(() => null);
    try {
      await ble.update(release, (phase, pct) => {
        setPercent(pct);
        setNotice(
          phase === "download"
            ? "Đang tải và xác minh firmware…"
            : phase === "send"
              ? "sending"
              : "Đã truyền đủ. Đang kiểm tra máy sau khởi động…",
        );
      });
      lastFruit.current = 0;
      setDevice(ble.info);
      update(emptySession);
      setNotice("verified");
    } catch (e) {
      setMessage("");
      setNotice(e instanceof Error ? e.message : "Cập nhật bị gián đoạn. Kết nối lại để kiểm tra.");
    } finally {
      window.removeEventListener("beforeunload", prevent);
      setBusy(false);
      await lock?.release().catch(() => {});
    }
  }
  function tap(reading: TapReading, fruit = false) {
    if (fruit && reading.qualityFlag === "OK") {
      const id = acceptedId(reading.seqId, handle.current?.info.progress, lastFruit.current);
      if (id == null) return;
      lastFruit.current = id;
      const summary = {
        ...aggregateFruit([reading]),
        finalClass: reading.classId,
        finalConfidence: reading.confidence,
      };
      update({ taps: [reading], lastAt: Date.now(), lastSeq: reading.seqId, result: summary });
      const record = {
        id: crypto.randomUUID(),
        taps: [reading],
        fromDevice: true,
        finalClass: reading.classId,
        finalConfidence: reading.confidence,
        createdAt: new Date().toISOString(),
      };
      setHistory((prev) => [{ ...record, coconutId: code(id) }, ...prev]);
      // Older firmware and clients that miss READY still leave the result view.
      timer.current = window.setTimeout(() => update(emptySession), 3000);
      return;
    }
    if (current.current.result) return;
    if (reading.qualityFlag !== "OK") return setMessage(qualityWarningText(reading.qualityFlag));
    const next = receive(current.current, reading, Date.now());
    if (next === current.current) return;
    update(next);
    if (!next.result) {
      timer.current = window.setTimeout(() => {
        if (current.current === next)
          update(emptySession, "Đã quá 10 giây giữa hai cú gõ. Hãy gõ lại từ đầu.");
      }, IDLE_MS);
      return;
    }
    const { finalClass, finalConfidence } = next.result;
    const record = {
      id: crypto.randomUUID(),
      taps: next.taps,
      finalClass,
      finalConfidence,
      createdAt: new Date().toISOString(),
    };
    setHistory((prev) => [{ ...record, coconutId: code(prev.length + 1) }, ...prev]);
  }
  function disconnect(warning = "") {
    request.current++;
    setNotice("");
    setRelease(null);
    setChecking(false);
    generation.current++;
    handle.current?.disconnect();
    handle.current = null;
    lastFruit.current = 0;
    setDevice(null);
    setScanning(false);
    connecting.current = false;
    update(emptySession, warning);
  }
  async function connect() {
    if (connecting.current || handle.current || busy) return;
    setNotice("");
    if (!isWebBluetoothSupported()) {
      setMessage(
        "Trình duyệt này chưa hỗ trợ Web Bluetooth. Hãy dùng Chrome hoặc Edge trên máy tính hay Chrome trên Android.",
      );
      return;
    }
    const id = ++generation.current;
    connecting.current = true;
    setScanning(true);
    setMessage("");
    try {
      const ble = await connectCoCoBle(
        (reading, fruit) => {
          if (generation.current === id) tap(reading, fruit);
        },
        () => {
          if (generation.current === id)
            disconnect("Đã mất kết nối. Đưa máy đo lại gần rồi kết nối lại.");
        },
        () => {
          if (generation.current === id) setMessage("Gói dữ liệu không hợp lệ. Hãy gõ lại.");
        },
        (info) => {
          if (generation.current !== id || !handle.current) return;
          setDevice(info);
          const progress = fruitProgress(info.progress);
          if (
            info.fruitMode &&
            current.current.result &&
            progress &&
            progress.id > lastFruit.current &&
            !progress.final
          )
            update(emptySession);
        },
      );
      if (id !== generation.current) return ble.disconnect();
      handle.current = ble;
      setDevice(ble.info);
      void checkRelease();
      setScanning(false);
      connecting.current = false;
    } catch (err) {
      if (id === generation.current)
        disconnect(
          err instanceof Error && err.name === "NotFoundError"
            ? "Chưa chọn máy đo. Bật Bluetooth và chọn CoCoNac trong danh sách."
            : "Không thể kết nối. Kiểm tra nguồn máy đo và ngắt kết nối Bluetooth ở thiết bị khác.",
        );
    }
  }
  function open(which: typeof panel) {
    setPanel(which);
    if (!dialog.current?.open) dialog.current?.showModal();
  }
  const records = (rows: FruitRecord[]) =>
    rows.map((row) => (
      <RecordRow
        key={row.id}
        row={row}
        change={(patch) =>
          setHistory((prev) => prev.map((r) => (r.id === row.id ? { ...r, ...patch } : r)))
        }
      />
    ));
  const empty = (
    <div className="empty">
      <Icon name="list" />
      {t("Chưa có lượt đo nào")}
    </div>
  );
  const status = scanning ? t("Đang tìm máy") : connected ? device.deviceName : t("Chưa kết nối");
  const retry = active.retry;
  const heading =
    !result && retry
      ? t("Gõ lại")
      : result
        ? t(title[result.finalClass])
        : !count
          ? connected
            ? t("Sẵn sàng đo")
            : t("Chờ dữ liệu")
          : count >= 5
            ? t("Cần gõ thêm")
            : t("Đang đo…");
  const hint = device?.fruitMode
    ? result
      ? t("Kết quả do máy đo xác nhận. Chờ 3 giây trước khi đổi trái.")
      : retry
        ? t("Máy chưa đủ dữ liệu. Hãy gõ lại trên cùng một trái.")
        : count
          ? t("Gõ thêm từng cú, chờ kết quả trên máy.")
          : t("Gõ đều quanh cùng một trái dừa.")
    : result
      ? done
        ? locale === "vi"
          ? "Ước tính từ " + count + " cú gõ hợp lệ."
          : "Estimate based on " + count + " valid taps."
        : t("Các cú gõ chưa đồng nhất. Hãy đo lại.")
      : connected
        ? count >= 5
          ? t("Gõ thêm từng cú, tối đa 7 cú cho trái này.")
          : t("Đặt máy sát vỏ dừa và gõ đều quanh trái.")
        : t("Kết nối máy đo để bắt đầu.");
  return (
    <>
      <header>
        <div className="wrap">
          <div className="brand">
            <img src="/icons/whole-coconut.svg" alt="" />
            CoCoNac
          </div>
          <nav>
            <button onClick={() => open("history")}>
              <Icon name="history" />
              {t("Lịch sử")}
            </button>
            <button onClick={() => open("help")}>
              <Icon name="help" />
              {t("Hướng dẫn")}
            </button>
            <div
              className="languages"
              role="group"
              aria-label={locale === "vi" ? "Ngôn ngữ web" : "Website language"}
            >
              {(["vi", "en"] as const).map((code) => (
                <button
                  key={code}
                  type="button"
                  lang={code}
                  title={code === "vi" ? "Tiếng Việt" : "English"}
                  aria-pressed={locale === code}
                  onClick={() => {
                    setLocale(code);
                    if (connected && handle.current) {
                      handle.current.language(code === "en" ? "EN" : "VI").catch(() => {});
                    }
                  }}
                >
                  {code.toUpperCase()}
                </button>
              ))}
            </div>
          </nav>
        </div>
      </header>
      <main className="wrap">
        <div className="pageTitle">
          <h1>{t("Đo độ chín dừa")}</h1>
          <span className={"status " + (connected ? "online" : "")}>
            <i />
            {status}
            {device?.batteryPct != null && (
              <span>
                {" "}
                · {device.batteryPct}% {locale === "vi" ? "pin" : "battery"}
              </span>
            )}
          </span>
        </div>
        {device && (
          <DevicePanel
            info={device}
            release={release}
            checking={checking}
            busy={busy}
            check={checkRelease}
            install={install}
            rollback={async()=>{
              try {
                await handle.current?.requestRollback();
                setNotice("Nhấn BOOT trên máy để quay về bản trước.");
              } catch(e) {
                setNotice(e instanceof Error ? e.message : "Rollback unavailable.");
              }
            }}
            language={async (mode) => {
              try {
                await handle.current!.language(mode);
                setMessage("");
              } catch (e) {
                setMessage("Không thể đổi ngôn ngữ OLED.");
                throw e;
              }
            }}
          />
        )}
        {notice && (
          <div className="update-note" role="status">
            {notice === "sending"
              ? (locale === "vi" ? "Đang nạp qua Bluetooth" : "Updating over Bluetooth") +
                " · " +
                percent +
                "%"
              : notice === "verified"
                ? locale === "vi"
                  ? `Đã xác nhận firmware ${device?.firmware} trên máy đo.`
                  : `Firmware ${device?.firmware} verified on the device.`
                : t(notice)}
            {busy && <progress value={percent} max="100" aria-label={t("Tiến độ cập nhật")} />}
          </div>
        )}
        {(message || device?.selfTestOk === false) && (
          <p role="alert">
            {t(message) || t("Máy đo chưa vượt qua bước tự kiểm tra. Hãy kiểm tra lại thiết bị.")}
          </p>
        )}
        <div className="grid">
          <section className="measure">
            <div className="meta">
              <span>
                {locale === "vi" ? "Trái" : "Coconut"}{" "}
                {code(device?.fruitMode ? active.id : history.length + (result ? 0 : 1))}
              </span>
              {connected && (
                <button disabled={busy} onClick={() => disconnect()}>
                  {t("Ngắt kết nối")}
                </button>
              )}
            </div>
            <div className="art">
              <div className="rings" />
              <img src="/fruit.svg" alt="" />
            </div>
            {busy ? (
              <button className="primary" disabled>
                {t("Đang cập nhật máy đo")}
              </button>
            ) : !connected ? (
              <button className="primary" disabled={scanning} onClick={connect}>
                <Icon name="bluetooth" size={23} />
                {scanning ? t("Đang tìm máy…") : t("Kết nối máy đo")}
              </button>
            ) : device.fruitMode ? (
              <button className="primary" disabled>
                <Icon name="wave" />
                {result
                  ? t("Chờ đo trái tiếp theo")
                  : retry
                    ? t("Chờ gõ lại")
                    : count
                      ? t("Đang nhận cú gõ")
                      : t("Đang chờ cú gõ")}
              </button>
            ) : result ? (
              <button className="primary" onClick={() => update(emptySession)}>
                <Icon name={done ? "arrow" : "restart"} />
                {done ? t("Đo trái tiếp theo") : t("Đo lại")}
              </button>
            ) : (
              <button className="primary" disabled={!count} onClick={() => update(emptySession)}>
                <Icon name={count ? "restart" : "wave"} />
                {count ? t("Đo lại từ đầu") : t("Đang chờ cú gõ")}
              </button>
            )}
          </section>
          <section className="result">
            <div className="between">
              <h2>
                <Icon name="wave" size={22} />
                {t("Kết quả đo")}
                {device?.fruitMode && result ? " · " + code(lastFruit.current) : ""}
              </h2>
              {result && (
                <span className="saved">
                  <Icon name="check" size={16} />
                  {savingError ? t("Trong phiên") : t("Đã lưu")}
                </span>
              )}
            </div>
            <div aria-live="polite">
              <h3>
                {heading}
                {done && <strong>{Math.min(99, result.finalConfidence)}%</strong>}
              </h3>
              <p>{hint}</p>
            </div>
            {!(device?.fruitMode && result) && (
              <div className="progress">
                <div className="between">
                  <span>{t("Cú gõ hợp lệ")}</span>
                  <b>
                    {count} / {target}
                  </b>
                </div>
                <div className="steps">
                  {Array.from({ length: target }, (_, i) => (
                    <span key={i} className={i < count ? "active" : ""} />
                  ))}
                </div>
              </div>
            )}
            <Scores taps={taps} />
            {!device?.fruitMode && count > 0 && (
              <small>{t("Điểm trung bình trên web có thể khác kết luận của máy đo.")}</small>
            )}
          </section>
        </div>
        <section className="recent">
          <div className="between">
            <h2>
              <Icon name="history" size={22} />
              {t("Lần đo gần đây")}
            </h2>
            {history.length > 0 && (
              <button onClick={() => open("history")}>
                {t("Xem tất cả")} <Icon name="arrow" size={16} />
              </button>
            )}
          </div>
          {history.length ? records(history.slice(0, 3)) : empty}
        </section>
        {savingError && (
          <p role="alert">
            {t("Không lưu được trên trình duyệt này. Hãy xuất CSV trước khi đóng trang.")}
          </p>
        )}
      </main>
      <dialog ref={dialog} aria-labelledby="modal-title">
        <div className="between">
          <h2 id="modal-title">
            {panel === "help"
              ? t("Cách đo dừa")
              : panel === "clear"
                ? t("Xóa lịch sử đo?")
                : t("Lịch sử đo")}
          </h2>
          <button aria-label={t("Đóng")} onClick={() => dialog.current?.close()}>
            <Icon name="close" />
          </button>
        </div>
        {panel === "help" ? (
          <>
            <ol>
              <li>
                {t("Bật máy CoCoNac và Bluetooth. Nhấn")} <b>{t("Kết nối máy đo")}</b>{" "}
                {t("rồi chọn CoCoNac.")}
              </li>
              <li>
                {t(
                  "Giữ máy cách vỏ khoảng 3–5 cm. Gõ 5 lần quanh cùng một trái, cách nhau khoảng 1 giây. Nếu cần, gõ thêm tối đa 2 lần.",
                )}
              </li>
              <li>
                {t(
                  "Chờ kết quả trên máy. Với bản 0.1.1, 0.1.2 và 0.1.3, máy tự chuyển lượt sau khi chốt kết quả. Nếu bản cũ hiện nút Đo trái tiếp theo, hãy nhấn nút đó.",
                )}
              </li>
            </ol>
            <p>
              {t(
                "Máy gửi tiến độ và kết quả từng trái qua Bluetooth. Với firmware cũ chỉ gửi từng cú, web sẽ ước tính kết quả. Khi cập nhật, không gõ và giữ trang mở.",
              )}
            </p>
            {(["premature", "mature", "overmature"] as const).map((id) => (
              <p className={id} key={id}>
                <i />
                <b>{t(title[id])}</b> · {t(CLASS_META[id].desc)}
              </p>
            ))}
          </>
        ) : panel === "history" ? (
          <>
            <p>{t("Lưu trên trình duyệt này. Chọn một lượt đo để xem chi tiết.")}</p>
            {legacy.length > 0 && (
              <p>
                <button onClick={() => download(legacy, "CoCoNac-v1.csv")}>
                  {t("Xuất CSV bản cũ")} ({legacy.length})
                </button>
                <br />
                {t("Dữ liệu cũ có thể gồm lượt đo thử.")}
              </p>
            )}
            {history.length ? (
              <>
                {records(history)}
                <div className="between actions">
                  <button className="danger" onClick={() => open("clear")}>
                    {t("Xóa lịch sử")}
                  </button>
                  <button onClick={() => download(history)}>
                    <Icon name="download" />
                    {t("Xuất CSV")}
                  </button>
                </div>
              </>
            ) : (
              empty
            )}
          </>
        ) : (
          <>
            <p>
              {locale === "vi"
                ? `Bạn sẽ xóa ${history.length} lượt đo đã lưu trên trình duyệt này.`
                : `This will delete ${history.length} saved measurement${history.length === 1 ? "" : "s"} from this browser.`}
            </p>
            <div className="between actions">
              <button onClick={() => open("history")}>{t("Hủy")}</button>
              <button
                className="danger"
                onClick={() => {
                  setHistory([]);
                  update(emptySession);
                  dialog.current?.close();
                }}
              >
                {t("Xóa tất cả")}
              </button>
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
