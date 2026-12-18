import { useEffect, useMemo, useRef, useState } from "react";
import {
  connectCoCoBle,
  isIosDevice,
  isWebBluetoothSupported,
  type BleConnectionHandle,
} from "./services/bleService";
import type {
  ActiveTab,
  ChipTelemetry,
  ConnectionStatus,
  FruitRecord,
  MaturityClass,
  QualityFlag,
  TapReading,
} from "./types";
import {
  aggregateFruit,
  CLASS_META,
  confidenceLabel,
  exportFruitsToCsv,
  qualityWarningText,
} from "./utils/coconut";

const STORAGE_KEY_HISTORY = "coco_fruit_history_v1";
const STORAGE_KEY_AUTONEXT = "coco_auto_next_n_v1";

const DEFAULT_TELEMETRY: ChipTelemetry = {
  deviceName: "Máy đo của tôi",
  batteryPct: 85,
  batteryMv: 4050,
  arenaUsedBytes: 42800,
  arenaLimitBytes: 65536,
  freeHeapKb: 184,
  freePsramKb: 7920,
  activeMic: "inmp441",
  fwVersion: "1.0",
  modelVersion: "cnn_int8_v1",
  hwRev: "esp32s3-n8r8-r1",
  numClasses: 3,
  bufferedCount: 0,
};

export function App() {
  const [tab, setTab] = useState<ActiveTab>("measure");
  const [connStatus, setConnStatus] = useState<ConnectionStatus>("demo");
  const [telemetry, setTelemetry] = useState<ChipTelemetry>(DEFAULT_TELEMETRY);
  const [fruitNumber, setFruitNumber] = useState(4);
  const [currentTaps, setCurrentTaps] = useState<TapReading[]>([
    {
      seqId: 1,
      tapIdx: 1,
      classId: "mature",
      confidence: 93,
      probs: [3, 93, 4],
      mic: "inmp441",
      qualityFlag: "OK",
      latencyDspMs: 38,
      latencyInferMs: 112,
      latencyTotalMs: 178,
      timestamp: "09:14",
    },
    {
      seqId: 2,
      tapIdx: 2,
      classId: "mature",
      confidence: 89,
      probs: [5, 89, 6],
      mic: "inmp441",
      qualityFlag: "OK",
      latencyDspMs: 36,
      latencyInferMs: 115,
      latencyTotalMs: 182,
      timestamp: "09:15",
    },
  ]);
  const [lastWarning, setLastWarning] = useState<QualityFlag | null>(null);
  const [pulseKey, setPulseKey] = useState(0);

  const [autoNextN, setAutoNextN] = useState<0 | 3 | 5>(() => {
    const saved = localStorage.getItem(STORAGE_KEY_AUTONEXT);
    return saved === "3" ? 3 : saved === "5" ? 5 : 0;
  });

  const [history, setHistory] = useState<FruitRecord[]>(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY_HISTORY);
      if (raw) return JSON.parse(raw) as FruitRecord[];
    } catch {
      // ignore
    }
    return [
      {
        id: "seed-1",
        coconutId: "BT-001",
        taps: [],
        finalClass: "premature",
        finalConfidence: 90,
        createdAt: new Date().toISOString(),
        variety: "xiem",
        environment: "field",
      },
      {
        id: "seed-2",
        coconutId: "BT-002",
        taps: [],
        finalClass: "mature",
        finalConfidence: 92,
        createdAt: new Date().toISOString(),
        variety: "xiem",
        environment: "field",
      },
      {
        id: "seed-3",
        coconutId: "BT-003",
        taps: [],
        finalClass: "overmature",
        finalConfidence: 88,
        createdAt: new Date().toISOString(),
        variety: "ta",
        environment: "field",
      },
    ];
  });

  // Modals & sheets
  const [showHelpModal, setShowHelpModal] = useState(false);
  const [showClearConfirm, setShowClearConfirm] = useState(false);
  const [selectedFruit, setSelectedFruit] = useState<FruitRecord | null>(null);
  const [showTechMode, setShowTechMode] = useState(false);
  const [bleErrorMsg, setBleErrorMsg] = useState<string | null>(null);

  // Tech metadata form
  const [techVariety, setTechVariety] = useState<"xiem" | "ta">("xiem");
  const [techEnv, setTechEnv] = useState<"indoor" | "field">("field");
  const [techGroundTruth, setTechGroundTruth] = useState<string>("");

  const bleHandleRef = useRef<BleConnectionHandle | null>(null);
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY_HISTORY, JSON.stringify(history));
  }, [history]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY_AUTONEXT, String(autoNextN));
  }, [autoNextN]);

  const fruitAgg = useMemo(() => aggregateFruit(currentTaps), [currentTaps]);

  const dailyCounts = useMemo(() => {
    let non = 0;
    let vua = 0;
    let gia = 0;
    for (const item of history) {
      if (item.finalClass === "premature" || item.finalClass === "immature_or_mature") non += 1;
      else if (item.finalClass === "mature") vua += 1;
      else if (item.finalClass === "overmature") gia += 1;
    }
    return { non, vua, gia };
  }, [history]);

  const handleIncomingTap = (reading: TapReading) => {
    setPulseKey((k) => k + 1);
    if (reading.qualityFlag !== "OK") {
      setLastWarning(reading.qualityFlag);
      return;
    }
    setLastWarning(null);
    setCurrentTaps((prev) => {
      const next = [...prev, { ...reading, tapIdx: prev.length + 1 }];
      const validCount = next.filter(
        (t) => t.qualityFlag === "OK" && t.classId !== "uncertain"
      ).length;
      if (autoNextN > 0 && validCount >= autoNextN) {
        setTimeout(() => commitCurrentFruit(next), 400);
      }
      return next;
    });
  };

  const commitCurrentFruit = (tapsSnapshot = currentTaps) => {
    const agg = aggregateFruit(tapsSnapshot);
    if (agg.validCount > 0) {
      const code = `BT-${String(fruitNumber).padStart(3, "0")}`;
      const newRec: FruitRecord = {
        id: `${Date.now()}`,
        coconutId: code,
        taps: tapsSnapshot,
        finalClass: agg.finalClass,
        finalConfidence: agg.finalConfidence,
        createdAt: new Date().toISOString(),
        variety: techVariety,
        environment: techEnv,
        groundTruth: techGroundTruth || undefined,
      };
      setHistory((prev) => [newRec, ...prev]);
    }
    setFruitNumber((n) => n + 1);
    setCurrentTaps([]);
    setLastWarning(null);
  };

  const handleUndoLastTap = () => {
    if (lastWarning) {
      setLastWarning(null);
      return;
    }
    setCurrentTaps((prev) => prev.slice(0, -1));
  };

  const handleConnectBle = async () => {
    setBleErrorMsg(null);
    if (!isWebBluetoothSupported()) {
      setBleErrorMsg(
        isIosDevice()
          ? "Safari không kết nối BLE cho chế độ đo. Để cập nhật firmware, xem hướng dẫn Wi-Fi ở mục Máy & Hỗ trợ. Hãy mở trang này bằng ứng dụng Bluefy hoặc WebBLE trên App Store."
          : "Trình duyệt hiện tại chưa hỗ trợ Web Bluetooth. Hãy dùng Chrome hoặc Edge qua HTTPS."
      );
      return;
    }

    setConnStatus("scanning");
    try {
      const handle = await connectCoCoBle(
        handleIncomingTap,
        () => {
          setConnStatus("disconnected");
        }
      );
      bleHandleRef.current = handle;
      setConnStatus("connected");
      const tel = await handle.readTelemetry();
      setTelemetry((prev) => ({
        ...prev,
        deviceName: handle.deviceName,
        ...tel,
      }));
    } catch (err) {
      setConnStatus("disconnected");
      const msg = err instanceof Error ? err.message : "";
      if (!msg.includes("cancelled") && !msg.includes("User cancelled")) {
        setBleErrorMsg(
          "Không tìm thấy máy đo. Có thể máy chưa bật hoặc ở cách điện thoại quá 10 m."
        );
      }
    }
  };

  const handleDisconnect = () => {
    bleHandleRef.current?.disconnect();
    bleHandleRef.current = null;
    setConnStatus("disconnected");
  };

  const simulateTap = (cls: MaturityClass, quality: QualityFlag = "OK") => {
    const conf =
      cls === "uncertain" ? 52 : Math.floor(86 + Math.random() * 11);
    const reading: TapReading = {
      seqId: Date.now() % 10000,
      tapIdx: currentTaps.length + 1,
      classId: cls,
      confidence: conf,
      probs:
        cls === "premature"
          ? [conf, 100 - conf, 0]
          : cls === "mature"
            ? [4, conf, 96 - conf]
            : [0, 100 - conf, conf],
      mic: telemetry.activeMic,
      qualityFlag: quality,
      latencyDspMs: 37,
      latencyInferMs: 114,
      latencyTotalMs: 181,
      timestamp: new Date().toLocaleTimeString("vi-VN", {
        hour: "2-digit",
        minute: "2-digit",
      }),
    };
    handleIncomingTap(reading);
  };

  const handleDownloadCsv = () => {
    const csv = exportFruitsToCsv(history);
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `coco_field_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const activeMeta = lastWarning
    ? null
    : currentTaps.length > 0
      ? CLASS_META[fruitAgg.finalClass]
      : null;

  const isLowBattery = telemetry.batteryPct < 15;
  const targetTapGoal = autoNextN > 0 ? autoNextN : 3;

  return (
    <div className="app-viewport">
      <div className="app-shell">
        {/* Sticky Header */}
        <header className="app-header">
          <div className="status-left">
            <span
              className={`status-dot ${
                connStatus === "connected" || connStatus === "demo"
                  ? "connected"
                  : connStatus === "scanning" || connStatus === "reconnecting"
                    ? "warning"
                    : "error"
              }`}
            />
            <span className="status-text">
              {connStatus === "connected" && "Đã nối máy đo"}
              {connStatus === "demo" && "Chế độ dùng thử"}
              {connStatus === "scanning" && "Đang tìm máy đo..."}
              {connStatus === "reconnecting" && "Đang nối lại..."}
              {connStatus === "disconnected" && "Chưa nối máy đo"}
            </span>
          </div>

          <div className={`battery-pill ${isLowBattery ? "low" : ""}`}>
            <img src="/assets/battery.svg" alt="" width={20} height={20} />
            <span>
              {connStatus === "disconnected"
                ? "Pin —"
                : `Pin ${telemetry.batteryPct}%`}
            </span>
          </div>

          <button
            type="button"
            className="help-btn"
            aria-label="Giải thích loại dừa"
            onClick={() => setShowHelpModal(true)}
          >
            <img src="/assets/help.svg" alt="" />
          </button>
        </header>

        {/* Scrollable Content */}
        <main className="app-main">
          {tab === "measure" && (
            <>
              {/* Low Battery Warning */}
              {isLowBattery && connStatus !== "disconnected" && (
                <div className="card" style={{ background: "#fdeaea", borderColor: "#e6b8b8" }}>
                  <strong style={{ color: "#8c2525", fontSize: 16 }}>
                    Pin máy đo còn dưới 15%
                  </strong>
                  <span style={{ color: "#8c2525", fontSize: 15 }}>
                    Máy gõ có thể yếu đi. Hãy cắm sạc cho máy đo.
                  </span>
                </div>
              )}

              {/* Disconnected / Connect prompt */}
              {connStatus === "disconnected" && (
                <div className="card">
                  <strong style={{ fontSize: 18 }}>Chưa kết nối máy đo CoCo</strong>
                  <p style={{ margin: 0, color: "#40574a", fontSize: 16 }}>
                    Bật công tắc nguồn trên tay cầm máy đo rồi bấm nút bên dưới để xem kết quả.
                  </p>
                  {bleErrorMsg && (
                    <div
                      style={{
                        background: "#fff0d3",
                        color: "#633900",
                        padding: 12,
                        borderRadius: 12,
                        fontSize: 15,
                      }}
                    >
                      {bleErrorMsg}
                    </div>
                  )}
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={handleConnectBle}
                  >
                    Kết nối Máy đo CoCo
                  </button>
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => {
                      setBleErrorMsg(null);
                      setConnStatus("demo");
                    }}
                  >
                    Dùng thử chế độ mô phỏng
                  </button>
                </div>
              )}

              {/* Fruit Progress Header */}
              <div className="fruit-header-row">
                <h1 className="fruit-title">
                  Trái #{String(fruitNumber).padStart(2, "0")}
                </h1>
                <p className="fruit-progress">
                  {currentTaps.length}/{targetTapGoal} lần gõ
                </p>
              </div>

              {/* Result Card */}
              {lastWarning ? (
                <div key={pulseKey} className="result-card warning pulse">
                  <p className="result-kicker">CẦN GÕ LẠI</p>
                  <h2 className="result-label" style={{ fontSize: 28 }}>
                    TIẾNG GÕ CHƯA RÕ
                  </h2>
                  <p className="result-desc">{qualityWarningText(lastWarning)}</p>
                  <div className="confidence-box">
                    <p className="confidence-text">
                      Không tính lần gõ này vào kết quả trái
                    </p>
                  </div>
                </div>
              ) : activeMeta ? (
                <div
                  key={pulseKey}
                  className={`result-card ${activeMeta.cardClass} pulse`}
                >
                  <p className="result-kicker">
                    {currentTaps.length >= targetTapGoal
                      ? "KẾT QUẢ TRÁI DỪA"
                      : "KẾT QUẢ TẠM TÍNH"}
                  </p>
                  <div className="coconut-art" aria-hidden="true">
                    <img
                      className="whole"
                      src="/assets/whole-coconut.svg"
                      alt=""
                    />
                    <img
                      className="half"
                      src="/assets/cut-half.svg"
                      alt=""
                    />
                  </div>
                  <h2 className="result-label">{activeMeta.title}</h2>
                  <p className="result-desc">{activeMeta.desc}</p>

                  <div className="confidence-box">
                    <p className="confidence-text">
                      {confidenceLabel(fruitAgg.finalConfidence)}
                    </p>
                    <div className="confidence-track">
                      <div
                        className="confidence-fill"
                        style={{
                          width: `${fruitAgg.finalConfidence}%`,
                          backgroundColor: activeMeta.barColor,
                        }}
                      />
                    </div>
                  </div>
                </div>
              ) : (
                <div className="result-card uncertain">
                  <p className="result-kicker">SẴN SÀNG ĐO</p>
                  <div className="coconut-art" aria-hidden="true">
                    <img
                      className="whole"
                      src="/assets/whole-coconut.svg"
                      alt=""
                    />
                    <img
                      className="half"
                      src="/assets/cut-half.svg"
                      alt=""
                    />
                  </div>
                  <h2 className="result-label" style={{ fontSize: 28 }}>
                    CHỜ TIẾNG GÕ
                  </h2>
                  <p className="result-desc">
                    Đặt máy sát vỏ dừa (3–5 cm) rồi bấm nút gõ trên tay cầm thiết bị.
                  </p>
                </div>
              )}

              {/* Valid Tap Chips */}
              {currentTaps.length > 0 && (
                <div className="taps-section">
                  <p className="section-label">Các lần gõ hợp lệ</p>
                  <div className="tap-chips">
                    {currentTaps.map((t) => (
                      <span
                        key={t.seqId}
                        className={`tap-chip ${t.qualityFlag !== "OK" ? "bad" : ""}`}
                      >
                        {t.tapIdx} · {CLASS_META[t.classId].shortTitle}{" "}
                        {t.confidence}%
                      </span>
                    ))}
                  </div>
                </div>
              )}

              <div className="hint-block">
                <strong>Bấm nút trên máy để gõ tiếp.</strong>
                <span>Đo trái mới sẽ lưu kết quả hiện tại.</span>
              </div>

              {/* Demo simulator strip (only when in Demo Mode) */}
              {connStatus === "demo" && (
                <div className="demo-strip">
                  <span style={{ fontSize: 14, fontWeight: 600, color: "#40574a" }}>
                    Giả lập nút gõ trên tay cầm máy đo (Chế độ thử nghiệm):
                  </span>
                  <div className="demo-btns">
                    <button
                      type="button"
                      className="demo-btn"
                      onClick={() => simulateTap("premature")}
                    >
                      + Dừa Non
                    </button>
                    <button
                      type="button"
                      className="demo-btn"
                      onClick={() => simulateTap("mature")}
                    >
                      + Dừa Vừa
                    </button>
                    <button
                      type="button"
                      className="demo-btn"
                      onClick={() => simulateTap("overmature")}
                    >
                      + Dừa Già
                    </button>
                    <button
                      type="button"
                      className="demo-btn"
                      onClick={() => simulateTap("mature", "NO_ONSET")}
                    >
                      + Tiếng gõ ồn
                    </button>
                  </div>
                </div>
              )}
            </>
          )}

          {tab === "history" && (
            <>
              <h1 className="fruit-title">Thống kê hôm nay</h1>
              <div className="summary-grid">
                <div className="summary-box" style={{ background: "#e2eef9", color: "#123d65" }}>
                  <p className="num">{dailyCounts.non}</p>
                  <p className="lbl">Dừa Non</p>
                </div>
                <div className="summary-box" style={{ background: "#e1eed3", color: "#123528" }}>
                  <p className="num">{dailyCounts.vua}</p>
                  <p className="lbl">Dừa Vừa</p>
                </div>
                <div className="summary-box" style={{ background: "#fce8bd", color: "#633900" }}>
                  <p className="num">{dailyCounts.gia}</p>
                  <p className="lbl">Dừa Già</p>
                </div>
              </div>

              <div className="row-between">
                <span className="section-label">
                  Các trái đã đo ({history.length})
                </span>
                {history.length > 0 && (
                  <button
                    type="button"
                    className="btn-ota-ghost"
                    style={{ color: "#8c2525", minHeight: 40 }}
                    onClick={() => setShowClearConfirm(true)}
                  >
                    Xóa lịch sử
                  </button>
                )}
              </div>

              {history.length === 0 ? (
                <div className="card-muted">
                  <p style={{ margin: 0, color: "#40574a", fontSize: 16 }}>
                    Chưa có trái nào được lưu. Đo xong bấm "Đo trái mới" để lưu vào đây.
                  </p>
                </div>
              ) : (
                history.map((item) => {
                  const meta = CLASS_META[item.finalClass];
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className="card"
                      style={{ textAlign: "left", cursor: "pointer" }}
                      onClick={() => setSelectedFruit(item)}
                    >
                      <div className="row-between">
                        <strong style={{ fontSize: 18 }}>
                          {item.coconutId}
                        </strong>
                        <span
                          style={{
                            padding: "4px 10px",
                            borderRadius: 999,
                            fontSize: 14,
                            fontWeight: 700,
                            background:
                              meta.cardClass === "premature"
                                ? "#e2eef9"
                                : meta.cardClass === "mature"
                                  ? "#e1eed3"
                                  : "#fce8bd",
                            color: meta.barColor,
                          }}
                        >
                          {meta.title} · {item.finalConfidence}%
                        </span>
                      </div>
                      <span style={{ fontSize: 15, color: "#40574a" }}>
                        {item.taps.length > 0
                          ? `${item.taps.length} lần gõ`
                          : "Mẫu tham khảo"}{" "}
                        · {new Date(item.createdAt).toLocaleTimeString("vi-VN", {
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </span>
                    </button>
                  );
                })
              )}
            </>
          )}

          {tab === "device" && (
            <>
              <h1 className="fruit-title">Máy đo &amp; Hỗ trợ</h1>

              {/* Device Status Card */}
              <div className="card">
                <div className="row-between">
                  <div>
                    <strong style={{ fontSize: 18 }}>{telemetry.deviceName}</strong>
                    <p style={{ margin: "2px 0 0", color: "#40574a", fontSize: 15 }}>
                      {connStatus === "connected"
                        ? "Đã kết nối qua Bluetooth"
                        : connStatus === "demo"
                          ? "Đang ở chế độ dùng thử"
                          : "Chưa kết nối"}
                    </p>
                  </div>
                  <strong style={{ fontSize: 18 }}>
                    {telemetry.batteryPct}%
                  </strong>
                </div>

                <div style={{ display: "flex", gap: 8 }}>
                  <button
                    type="button"
                    className="btn-primary"
                    style={{ flex: 1 }}
                    onClick={handleConnectBle}
                  >
                    {connStatus === "connected" ? "Đổi máy đo" : "Kết nối máy đo"}
                  </button>
                  {connStatus === "connected" && (
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={handleDisconnect}
                    >
                      Ngắt
                    </button>
                  )}
                </div>
              </div>

              <section className="card" aria-labelledby="wifi-update-title">
                <strong id="wifi-update-title" style={{ fontSize: 17 }}>Cập nhật máy đo qua Wi-Fi</strong>
                <p style={{ margin: 0 }}>Dùng được trên Safari. Không cần kết nối Bluetooth.</p>
                <ol style={{ margin: 0, paddingLeft: 22, lineHeight: 1.6 }}>
                  <li>Lưu gói CoCo đã ký (.bin) vào Tệp trên máy trước khi chuyển Wi-Fi.</li>
                  <li>Giữ nguồn điện ổn định. Khi máy đo đang nghỉ, giữ BOOT 3 giây rồi thả.</li>
                  <li>Trong Cài đặt, kết nối Wi-Fi CoCo-XXXX của máy đo. Chọn giữ kết nối khi có cảnh báo không có Internet.</li>
                  <li>Mở trang trên máy đo, chọn tệp và nhấn Cập nhật. Chờ 15 giây sau khi ghi rồi mở lại chế độ này để kiểm tra phiên bản.</li>
                </ol>
                <a className="btn-ota-primary" href="http://192.168.4.1/" target="_blank" rel="noopener noreferrer"
                   style={{ textAlign: "center", textDecoration: "none", display: "block" }}>
                  Mở máy đo · 192.168.4.1
                </a>
                <small>Nếu không mở được, nhập http://192.168.4.1/ trực tiếp trong Safari khi đã kết nối Wi-Fi CoCo.</small>
              </section>

              {/* Auto-next setting */}
              <div className="card">
                <strong style={{ fontSize: 17 }}>Tự sang trái mới</strong>
                <p style={{ margin: 0, fontSize: 15, color: "#40574a" }}>
                  Tự lưu và chuyển sang trái tiếp theo sau khi đủ số lần gõ:
                </p>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8 }}>
                  {([0, 3, 5] as const).map((n) => (
                    <button
                      key={n}
                      type="button"
                      className={autoNextN === n ? "btn-primary" : "btn-secondary"}
                      style={{ minHeight: 48 }}
                      onClick={() => setAutoNextN(n)}
                    >
                      {n === 0 ? "Tắt" : `${n} lần`}
                    </button>
                  ))}
                </div>
              </div>

              {/* Quick 3-step guide */}
              <div className="card">
                <strong style={{ fontSize: 17 }}>Hướng dẫn nhanh 3 bước</strong>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <img src="/assets/power.svg" alt="" width={28} height={28} />
                  <span style={{ fontSize: 15 }}>
                    <strong>Bước 1:</strong> Bật máy đo và kết nối trên trang web.
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <img src="/assets/tap.svg" alt="" width={28} height={28} />
                  <span style={{ fontSize: 15 }}>
                    <strong>Bước 2:</strong> Đặt sát vỏ dừa 3–5 cm và bấm nút trên tay cầm.
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <img src="/assets/eye.svg" alt="" width={28} height={28} />
                  <span style={{ fontSize: 15 }}>
                    <strong>Bước 3:</strong> Xem kết quả Dừa Non / Vừa / Già trên màn hình.
                  </span>
                </div>
              </div>

              {/* Hidden Technical Mode Toggle */}
              <div className="card-muted">
                <button
                  type="button"
                  className="btn-secondary"
                  style={{ width: "100%" }}
                  onClick={() => setShowTechMode((v) => !v)}
                >
                  {showTechMode
                    ? "Ẩn Chế độ Kỹ thuật"
                    : "Cài đặt nâng cao (Dành cho kỹ thuật)"}
                </button>

                {showTechMode && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 6 }}>
                    <div className="kv-row">
                      <span>Firmware / Model</span>
                      <strong>{telemetry.fwVersion} / {telemetry.modelVersion}</strong>
                    </div>
                    <div className="kv-row">
                      <span>Cảm biến</span>
                      <strong>{telemetry.activeMic}</strong>
                    </div>
                    <div className="kv-row">
                      <span>Tensor Arena</span>
                      <strong>
                        {(telemetry.arenaUsedBytes / 1024).toFixed(1)} / 64.0 KB
                      </strong>
                    </div>
                    <div className="kv-row">
                      <span>Free Heap / PSRAM</span>
                      <strong>
                        {telemetry.freeHeapKb} KB / {telemetry.freePsramKb} KB
                      </strong>
                    </div>
                    <div className="kv-row">
                      <span>Tap-to-OLED gần nhất</span>
                      <strong>
                        {currentTaps[currentTaps.length - 1]?.latencyTotalMs ?? 180} ms (≤ 300 ms)
                      </strong>
                    </div>

                    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 6 }}>
                      <label style={{ fontSize: 14 }}>
                        Giống dừa
                        <select
                          value={techVariety}
                          onChange={(e) => setTechVariety(e.target.value as "xiem" | "ta")}
                          style={{ width: "100%", padding: 8, borderRadius: 8, marginTop: 4 }}
                        >
                          <option value="xiem">xiem</option>
                          <option value="ta">ta</option>
                        </select>
                      </label>
                      <label style={{ fontSize: 14 }}>
                        Môi trường
                        <select
                          value={techEnv}
                          onChange={(e) => setTechEnv(e.target.value as "indoor" | "field")}
                          style={{ width: "100%", padding: 8, borderRadius: 8, marginTop: 4 }}
                        >
                          <option value="field">field</option>
                          <option value="indoor">indoor</option>
                        </select>
                      </label>
                    </div>
                    <label style={{ fontSize: 14 }}>
                      Nhãn thực tế (sau khi bổ)
                      <select
                        value={techGroundTruth}
                        onChange={(e) => setTechGroundTruth(e.target.value)}
                        style={{ width: "100%", padding: 8, borderRadius: 8, marginTop: 4 }}
                      >
                        <option value="">(Chưa nhập)</option>
                        <option value="0">0 - premature</option>
                        <option value="1">1 - mature</option>
                        <option value="2">2 - overmature</option>
                      </select>
                    </label>
                    <button
                      type="button"
                      className="btn-primary"
                      onClick={handleDownloadCsv}
                    >
                      Xuất CSV (metadata.csv)
                    </button>
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() =>
                        setTelemetry((t) => ({
                          ...t,
                          batteryPct: t.batteryPct < 30 ? 85 : 14,
                        }))
                      }
                    >
                      Test ngưỡng Pin ({telemetry.batteryPct < 30 ? "Đặt lại 85%" : "Giả lập pin 14%"})
                    </button>
                  </div>
                )}
              </div>
            </>
          )}
        </main>

        {/* Action Bar (only on Đo dừa tab) */}
        {tab === "measure" && (
          <div className="action-bar">
            <button
              type="button"
              className="btn-secondary"
              disabled={currentTaps.length === 0 && !lastWarning}
              onClick={handleUndoLastTap}
            >
              Xóa lần vừa gõ
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={() => commitCurrentFruit()}
            >
              Đo trái mới
            </button>
          </div>
        )}

        {/* Sticky Bottom Nav */}
        <nav className="bottom-nav" aria-label="Điều hướng chính">
          <button
            type="button"
            className={`nav-btn ${tab === "measure" ? "active" : ""}`}
            onClick={() => setTab("measure")}
          >
            <img src="/assets/measure.svg" alt="" />
            <span>Đo dừa</span>
          </button>
          <button
            type="button"
            className={`nav-btn ${tab === "history" ? "active" : ""}`}
            onClick={() => setTab("history")}
          >
            <img src="/assets/history.svg" alt="" />
            <span>Lịch sử</span>
          </button>
          <button
            type="button"
            className={`nav-btn ${tab === "device" ? "active" : ""}`}
            onClick={() => setTab("device")}
          >
            <img src="/assets/machine.svg" alt="" />
            <span>Máy &amp; Hỗ trợ</span>
          </button>
        </nav>

        {/* Modal: Giải thích loại dừa (?) */}
        {showHelpModal && (
          <div className="modal-backdrop" onClick={() => setShowHelpModal(false)}>
            <div className="modal-sheet" onClick={(e) => e.stopPropagation()}>
              <h2 style={{ margin: 0, fontSize: 20 }}>Cách đọc 3 loại dừa</h2>
              <div className="card-muted" style={{ background: "#e2eef9", color: "#123d65" }}>
                <strong>Dừa Non (Đèn xanh dương)</strong>
                <span>Nhiều nước, cơm mỏng.</span>
              </div>
              <div className="card-muted" style={{ background: "#e1eed3", color: "#123528" }}>
                <strong>Dừa Vừa (Đèn xanh lá)</strong>
                <span>Cơm dày, đúng độ thu hoạch.</span>
              </div>
              <div className="card-muted" style={{ background: "#fce8bd", color: "#633900" }}>
                <strong>Dừa Già (Đèn vàng cam)</strong>
                <span>Cơm cứng, thích hợp nạo hoặc ép dầu.</span>
              </div>
              <button
                type="button"
                className="btn-primary"
                onClick={() => setShowHelpModal(false)}
              >
                Đã hiểu
              </button>
            </div>
          </div>
        )}

        {/* Modal: Chi tiết trái đã lưu */}
        {selectedFruit && (
          <div className="modal-backdrop" onClick={() => setSelectedFruit(null)}>
            <div className="modal-sheet" onClick={(e) => e.stopPropagation()}>
              <h2 style={{ margin: 0, fontSize: 20 }}>
                {selectedFruit.coconutId} · {CLASS_META[selectedFruit.finalClass].title}
              </h2>
              <p style={{ margin: 0, color: "#40574a" }}>
                Độ chắc chắn: {selectedFruit.finalConfidence}% · {selectedFruit.taps.length} lần gõ
              </p>
              <button
                type="button"
                className="btn-primary"
                onClick={() => setSelectedFruit(null)}
              >
                Đóng
              </button>
            </div>
          </div>
        )}

        {/* Modal: Xác nhận xóa lịch sử */}
        {showClearConfirm && (
          <div className="modal-backdrop" onClick={() => setShowClearConfirm(false)}>
            <div className="modal-sheet" onClick={(e) => e.stopPropagation()}>
              <h2 style={{ margin: 0, fontSize: 20 }}>Xóa toàn bộ lịch sử?</h2>
              <p style={{ margin: 0, color: "#40574a" }}>
                Các trái dừa đã lưu hôm nay sẽ bị xóa khỏi điện thoại và không khôi phục lại được.
              </p>
              <button
                type="button"
                className="btn-danger"
                onClick={() => {
                  setHistory([]);
                  setShowClearConfirm(false);
                }}
              >
                Xóa lịch sử
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setShowClearConfirm(false)}
              >
                Giữ lại
              </button>
            </div>
          </div>
        )}

      </div>
    </div>
  );
}

export default App;
