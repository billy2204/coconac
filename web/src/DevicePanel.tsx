import { useState } from "react";
import type { DeviceInfo } from "./types";
import { isNewer, type Release } from "./services/firmware";

type Props = {
  info: DeviceInfo;
  release: Release | null;
  checking: boolean;
  busy: boolean;
  check: () => void;
  install: () => void;
  language: (mode: "VI" | "EN" | "BI") => Promise<void>;
};
export function DevicePanel({ info, release, checking, busy, check, install, language }: Props) {
  const [lang, setLang] = useState("");
  const [confirm, setConfirm] = useState(false);
  const available =
    !!release &&
    !!info.hasOta &&
    info.hardware === release.hardware &&
    !!info.firmware &&
    !!info.build &&
    isNewer(release, info.firmware, info.build);
  const mv = info.batteryMv;
  const power =
    mv && mv > 8400
      ? "Kiểm tra điện áp"
      : info.batteryPct == null
        ? "Chưa đọc được pin"
        : info.batteryPct + "%";
  const reason =
    !info.ready || info.selfTestOk !== true
      ? "Máy chưa hoàn tất tự kiểm tra."
      : !mv || mv > 8400 || info.batteryPct == null || info.batteryPct < 30
        ? "Kiểm tra nguồn và sạc đến ít nhất 30%."
        : /\d\/[57]/.test(info.progress ?? "")
          ? "Chờ máy đo xong."
          : "";
  return (
    <section className="device-panel" aria-label="Máy đo">
      <div className="device-head">
        <div>
          <h2>{info.deviceName}</h2>
          <span>{info.hardware || "Máy đo độ chín dừa"}</span>
        </div>
        <div>
          <span>Pin</span>
          <strong>
            {power}
            {mv ? " · " + (mv / 1000).toFixed(2) + " V" : ""}
          </strong>
        </div>
        <div>
          <span>Firmware</span>
          <strong>{info.firmware || "Chưa đọc được"}</strong>
        </div>
        <div>
          <span>MAC máy đo</span>
          <strong>{info.mac || "—"}</strong>
        </div>
      </div>
      <div className="device-actions">
        <span>
          {info.activeMic === "inmp441" ? "INMP441" : (info.activeMic ?? "Mic")} ·{" "}
          {info.selfTestOk == null
            ? "Chưa có trạng thái"
            : info.selfTestOk
              ? "Tự kiểm tra đạt"
              : "Cần kiểm tra máy"}
          {info.build ? " · Build " + info.build : ""}
        </span>
        <label>
          OLED{" "}
          <select
            disabled={busy}
            value={lang}
            onChange={async (e) => {
              const value = e.target.value as "VI" | "EN" | "BI";
              try {
                await language(value);
                setLang(value);
              } catch {
                setLang("");
              }
            }}
          >
            <option value="" disabled>
              Ngôn ngữ
            </option>
            <option value="VI">Tiếng Việt</option>
            <option value="EN">English</option>
            <option value="BI">Song ngữ</option>
          </select>
        </label>
      </div>
      {!busy && (
        <div className="release">
          <div>
            {available && release ? (
              <>
                <b>Có bản mới {release.version}</b>
                <p>{release.notes}</p>
                {reason && <p>{reason}</p>}
                {confirm && (
                  <p>Giữ máy bật, ngừng gõ và giữ trang này mở cho tới khi máy khởi động lại.</p>
                )}
              </>
            ) : checking ? (
              "Đang kiểm tra bản mới…"
            ) : !release ? (
              "Không tải được thông tin cập nhật."
            ) : !info.hasOta || info.hardware !== release.hardware ? (
              "Máy chưa hỗ trợ cập nhật qua web."
            ) : release.version === info.firmware ? (
              "Đang dùng phiên bản mới nhất."
            ) : (
              "Không có bản cập nhật phù hợp."
            )}
          </div>
          {available ? (
            <div className="release-buttons">
              {confirm && <button onClick={() => setConfirm(false)}>Để sau</button>}
              <button
                className="upgrade"
                disabled={!!reason}
                onClick={() => {
                  if (!confirm) setConfirm(true);
                  else {
                    setConfirm(false);
                    install();
                  }
                }}
              >
                {confirm ? "Xác nhận nạp" : "Cập nhật"}
              </button>
            </div>
          ) : (
            <button disabled={checking} onClick={check}>
              Kiểm tra lại
            </button>
          )}
        </div>
      )}
    </section>
  );
}
