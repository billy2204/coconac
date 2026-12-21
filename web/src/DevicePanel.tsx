import { useLocale } from "./Locale";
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
  rollback: () => Promise<void>;
  language: (mode: "VI" | "EN" | "BI") => Promise<void>;
};
export function DevicePanel({ info, release, checking, busy, check, install, rollback, language }: Props) {
  const { t } = useLocale();
  const [lang, setLang] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [confirmRollback, setConfirmRollback] = useState(false);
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
      ? t("Kiểm tra điện áp")
      : info.batteryPct == null
        ? t("Chưa đọc được pin")
        : info.batteryPct + "%";
  const reason =
    !info.ready || info.selfTestOk !== true
      ? t("Máy chưa hoàn tất tự kiểm tra.")
      : !mv || mv > 8400 || info.batteryPct == null || info.batteryPct < 30
        ? t("Kiểm tra nguồn và sạc đến ít nhất 30%.")
        : /\d\/[57]/.test(info.progress ?? "")
          ? t("Chờ máy đo xong.")
          : "";
  return (
    <section className="device-panel" aria-label={t("Máy đo")}>
      {(info.build ?? 0) >= 2026122108 && <p role="note">{t("Chế độ thử nghiệm. Mọi kết quả hợp lệ được hiển thị và lưu là dừa già. Kết quả này không phản ánh nhãn gốc của model.")}</p>}
      <div className="device-head">
        <div>
          <h2>{info.deviceName}</h2>
          <span>{info.hardware || t("Máy đo độ chín dừa")}</span>
        </div>
        <div>
          <span>{t("Pin")}</span>
          <strong>
            {power}
            {mv ? " · " + (mv / 1000).toFixed(2) + " V" : ""}
          </strong>
        </div>
        <div>
          <span>Firmware</span>
          <strong>{info.firmware || t("Chưa đọc được")}</strong>
        </div>
        <div>
          <span>{t("MAC máy đo")}</span>
          <strong>{info.mac || "—"}</strong>
        </div>
      </div>
      <div className="device-actions">
        <span>
          {info.activeMic === "inmp441" ? "INMP441" : (info.activeMic ?? "Mic")} ·{" "}
          {info.selfTestOk == null
            ? t("Chưa có trạng thái")
            : info.selfTestOk
              ? t("Tự kiểm tra đạt")
              : t("Cần kiểm tra máy")}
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
              {t("Ngôn ngữ")}
            </option>
            <option value="VI">Tiếng Việt</option>
            <option value="EN">English</option>
            <option value="BI">{t("Song ngữ")}</option>
          </select>
        </label>
      </div>
      {!busy && (
        <div className="release">
          <div>
            {available && release ? (
              <>
                <b>
                  {t("Có bản mới")} {release.version} · Build {release.build}
                </b>
                <p>{t(release.notes)}</p>
                {reason && <p>{reason}</p>}
                {confirm && (
                  <p>
                    {t("Giữ máy bật, ngừng gõ và giữ trang này mở cho tới khi máy khởi động lại.")}
                  </p>
                )}
              </>
            ) : checking ? (
              t("Đang kiểm tra bản mới…")
            ) : !release ? (
              t("Không tải được thông tin cập nhật.")
            ) : !info.hasOta || info.hardware !== release.hardware ? (
              t("Máy chưa hỗ trợ cập nhật qua web.")
            ) : release.version === info.firmware ? (
              t("Đang dùng phiên bản mới nhất.")
            ) : (
              t("Không có bản cập nhật phù hợp.")
            )}
          </div>
          {available ? (
            <div className="release-buttons">
              {confirm && <button onClick={() => setConfirm(false)}>{t("Để sau")}</button>}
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
                {confirm ? t("Xác nhận nạp") : t("Cập nhật")}
              </button>
            </div>
          ) : (
            <button disabled={checking} onClick={check}>
              {t("Kiểm tra lại")}
            </button>
          )}
        </div>
      )}
      {(info.build ?? 0) >= 2026122108 && !busy && <div className="release">
        <span>{confirmRollback ? t("Nhấn nút BOOT trên máy trong 20 giây sau khi gửi yêu cầu.") : t("Quay về firmware trước đã được xác nhận.")}</span>
        <button type="button" onClick={async()=>{
          if(!confirmRollback){setConfirmRollback(true);return}
          setConfirmRollback(false);
          await rollback();
        }}>{confirmRollback ? t("Xác nhận quay về") : t("Quay về bản trước")}</button>
      </div>}
    </section>
  );
}
