import { useEffect, useRef, useState } from "react";
import {
  connectCoCoBle,
  isWebBluetoothSupported,
  type BleConnectionHandle,
} from "./services/bleService";
import type { ChipTelemetry, FruitRecord, MaturityClass, TapReading } from "./types";
import { aggregateFruit, CLASS_META, exportFruitsToCsv, qualityWarningText } from "./utils/coconut";
import { emptySession, IDLE_MS, receive, type Session } from "./session";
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
  const { ids, scores } = aggregateFruit(taps);
  return (
    <div className="scores">
      {ids.map((id, i) => (
        <div key={id} className={id}>
          <span>
            <i />
            {title[id]}
          </span>
          <div className="rail">
            <div style={{ width: scores[i] + "%" }} />
          </div>
          <b>{taps.length ? Math.round(scores[i]) + "%" : "—"}</b>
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
  const date = new Date(row.createdAt);
  return (
    <details>
      <summary>
        <b>{row.coconutId}</b>
        <time>
          {date.toLocaleString("vi-VN", {
            hour: "2-digit",
            minute: "2-digit",
            day: "2-digit",
            month: "2-digit",
          })}
        </time>
        <span className={row.finalClass}>
          <i />
          {title[row.finalClass]}
        </span>
        <b>{row.finalClass === "uncertain" ? "—" : row.finalConfidence + "%"}</b>
        <Icon name="arrow" size={16} />
      </summary>
      <section className="detail">
        <b>
          {row.taps.length} cú gõ · {date.toLocaleDateString("vi-VN")}
        </b>
        <Scores taps={row.taps} />
        <div className="fields">
          <label>
            Giống dừa
            <select
              value={row.variety ?? ""}
              onChange={(e) =>
                change({ variety: (e.target.value as FruitRecord["variety"]) || undefined })
              }
            >
              <option value="">Chưa chọn</option>
              <option value="xiem">Xiêm</option>
              <option value="ta">Ta</option>
            </select>
          </label>
          <label>
            Môi trường
            <select
              value={row.environment ?? ""}
              onChange={(e) =>
                change({ environment: (e.target.value as FruitRecord["environment"]) || undefined })
              }
            >
              <option value="">Chưa chọn</option>
              <option value="field">Ngoài vườn</option>
              <option value="indoor">Trong nhà</option>
            </select>
          </label>
          <label>
            Sau khi bổ
            <select
              value={row.groundTruth ?? ""}
              onChange={(e) => change({ groundTruth: e.target.value })}
            >
              <option value="">Chưa rõ</option>
              <option value="0">Non</option>
              <option value="1">Vừa</option>
              <option value="2">Già</option>
            </select>
          </label>
        </div>
      </section>
    </details>
  );
}

export default function App() {
  const [history, setHistory] = useState(() => loadHistory());
  const [legacy] = useState(() => loadHistory("coco_fruit_history_v1"));
  const [savingError, setSavingError] = useState(false);
  const [session, setSession] = useState(emptySession);
  const [scanning, setScanning] = useState(false);
  const [device, setDevice] = useState<Partial<ChipTelemetry> | null>(null);
  const [message, setMessage] = useState("");
  const [panel, setPanel] = useState<"help" | "history" | "clear">("help");
  const dialog = useRef<HTMLDialogElement>(null);
  const handle = useRef<BleConnectionHandle | null>(null);
  const connecting = useRef(false);
  const current = useRef<Session>(emptySession);
  const timer = useRef<number>();
  const generation = useRef(0);
  const { taps, result } = session;
  const count = taps.length;
  const target = count > 5 || (count === 5 && !result) ? 7 : 5;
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
  function tap(reading: TapReading) {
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
    generation.current++;
    handle.current?.disconnect();
    handle.current = null;
    setDevice(null);
    setScanning(false);
    connecting.current = false;
    update(emptySession, warning);
  }
  async function connect() {
    if (connecting.current || handle.current) return;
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
        (reading) => {
          if (generation.current === id) tap(reading);
        },
        () => {
          if (generation.current === id)
            disconnect("Đã mất kết nối. Đưa máy đo lại gần rồi kết nối lại.");
        },
        () => {
          if (generation.current === id) setMessage("Gói dữ liệu không hợp lệ. Hãy gõ lại.");
        },
      );
      if (id !== generation.current) return ble.disconnect();
      handle.current = ble;
      setDevice({ deviceName: ble.deviceName });
      setScanning(false);
      connecting.current = false;
      const info = await ble.readTelemetry().catch(() => ({}));
      if (id === generation.current) setDevice({ deviceName: ble.deviceName, ...info });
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
      Chưa có lượt đo nào
    </div>
  );
  const status = scanning ? "Đang tìm máy" : connected ? device.deviceName : "Chưa kết nối";
  const heading = result
    ? title[result.finalClass]
    : !count
      ? connected
        ? "Sẵn sàng đo"
        : "Chờ dữ liệu"
      : count >= 5
        ? "Cần gõ thêm"
        : "Đang đo…";
  const hint = result
    ? done
      ? "Ước tính từ " + count + " cú gõ hợp lệ."
      : "Các cú gõ chưa đồng nhất. Hãy đo lại."
    : connected
      ? count >= 5
        ? "Gõ thêm từng cú, tối đa 7 cú cho trái này."
        : "Đặt máy sát vỏ dừa và gõ đều quanh trái."
      : "Kết nối máy đo để bắt đầu.";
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
              Lịch sử
            </button>
            <button onClick={() => open("help")}>
              <Icon name="help" />
              Hướng dẫn
            </button>
          </nav>
        </div>
      </header>
      <main className="wrap">
        <div className="pageTitle">
          <h1>Đo độ chín dừa</h1>
          <span className={"status " + (connected ? "online" : "")}>
            <i />
            {status}
            {!!device?.batteryMv && <span> · {device.batteryPct}% pin</span>}
          </span>
        </div>
        {(message || device?.selfTestOk === false) && (
          <p role="alert">
            {message || "Máy đo chưa vượt qua bước tự kiểm tra. Hãy kiểm tra lại thiết bị."}
          </p>
        )}
        <div className="grid">
          <section className="measure">
            <div className="meta">
              <span>Trái {code(history.length + (result ? 0 : 1))}</span>
              {connected && <button onClick={() => disconnect()}>Ngắt kết nối</button>}
            </div>
            <div className="art">
              <div className="rings" />
              <img src="/fruit.svg" alt="" />
            </div>
            {!connected ? (
              <button className="primary" disabled={scanning} onClick={connect}>
                <Icon name="bluetooth" size={23} />
                {scanning ? "Đang tìm máy…" : "Kết nối máy đo"}
              </button>
            ) : result ? (
              <button className="primary" onClick={() => update(emptySession)}>
                <Icon name={done ? "arrow" : "restart"} />
                {done ? "Đo trái tiếp theo" : "Đo lại"}
              </button>
            ) : (
              <button className="primary" disabled={!count} onClick={() => update(emptySession)}>
                <Icon name={count ? "restart" : "wave"} />
                {count ? "Đo lại từ đầu" : "Đang chờ cú gõ"}
              </button>
            )}
          </section>
          <section className="result">
            <div className="between">
              <h2>
                <Icon name="wave" size={22} />
                Kết quả đo
              </h2>
              {result && (
                <span className="saved">
                  <Icon name="check" size={16} />
                  {savingError ? "Trong phiên" : "Đã lưu"}
                </span>
              )}
            </div>
            <div aria-live="polite">
              <h3>
                {heading}
                {done && <strong>{result.finalConfidence}%</strong>}
              </h3>
              <p>{hint}</p>
            </div>
            <div className="progress">
              <div className="between">
                <span>Cú gõ hợp lệ</span>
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
            <Scores taps={taps} />
            {count > 0 && <small>Điểm trung bình trên web có thể khác kết luận của máy đo.</small>}
          </section>
        </div>
        <section className="recent">
          <div className="between">
            <h2>
              <Icon name="history" size={22} />
              Lần đo gần đây
            </h2>
            {history.length > 0 && (
              <button onClick={() => open("history")}>
                Xem tất cả <Icon name="arrow" size={16} />
              </button>
            )}
          </div>
          {history.length ? records(history.slice(0, 3)) : empty}
        </section>
        {savingError && (
          <p role="alert">
            Không lưu được trên trình duyệt này. Hãy xuất CSV trước khi đóng trang.
          </p>
        )}
      </main>
      <dialog ref={dialog} aria-labelledby="modal-title">
        <div className="between">
          <h2 id="modal-title">
            {panel === "help"
              ? "Cách đo dừa"
              : panel === "clear"
                ? "Xóa lịch sử đo?"
                : "Lịch sử đo"}
          </h2>
          <button aria-label="Đóng" onClick={() => dialog.current?.close()}>
            <Icon name="close" />
          </button>
        </div>
        {panel === "help" ? (
          <>
            <ol>
              <li>
                Bật máy CoCoNac và Bluetooth. Nhấn <b>Kết nối máy đo</b> rồi chọn CoCoNac.
              </li>
              <li>
                Giữ máy cách vỏ khoảng 3–5 cm. Gõ 5 lần quanh cùng một trái, cách nhau khoảng 1
                giây. Nếu cần, gõ thêm tối đa 2 lần.
              </li>
              <li>
                Chờ máy sẵn sàng rồi chọn <b>Đo trái tiếp theo</b>. Nếu ngừng gõ 10 giây khi đang
                đo, web sẽ bắt đầu lại.
              </li>
            </ol>
            <p>
              Web chỉ nhận điểm từng cú gõ qua Bluetooth. Điểm phần trăm là trung bình của các cú
              máy gửi. Máy có thêm dữ liệu để kết luận. Nếu hai kết quả khác nhau, hãy xem màn hình
              trên máy.
            </p>
            {(["premature", "mature", "overmature"] as const).map((id) => (
              <p className={id} key={id}>
                <i />
                <b>{title[id]}</b> · {CLASS_META[id].desc}
              </p>
            ))}
          </>
        ) : panel === "history" ? (
          <>
            <p>Lưu trên trình duyệt này. Chọn một lượt đo để xem chi tiết.</p>
            {legacy.length > 0 && (
              <p>
                <button onClick={() => download(legacy, "CoCoNac-v1.csv")}>
                  Xuất CSV bản cũ ({legacy.length})
                </button>
                <br />
                Dữ liệu cũ có thể gồm lượt đo thử.
              </p>
            )}
            {history.length ? (
              <>
                {records(history)}
                <div className="between actions">
                  <button className="danger" onClick={() => open("clear")}>
                    Xóa lịch sử
                  </button>
                  <button onClick={() => download(history)}>
                    <Icon name="download" />
                    Xuất CSV
                  </button>
                </div>
              </>
            ) : (
              empty
            )}
          </>
        ) : (
          <>
            <p>Bạn sẽ xóa {history.length} lượt đo đã lưu trên trình duyệt này.</p>
            <div className="between actions">
              <button onClick={() => open("history")}>Hủy</button>
              <button
                className="danger"
                onClick={() => {
                  setHistory([]);
                  update(emptySession);
                  dialog.current?.close();
                }}
              >
                Xóa tất cả
              </button>
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
