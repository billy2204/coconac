"""Hardware-In-The-Loop (HIL) benchmark & verification of CoCo model on physical ESP32-S3 over Serial."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import serial
import tensorflow as tf

from coco.config import PipelineConfig
from coco.datasets import discover_dataset, group_stratified_split, verify_no_group_leakage
from coco.evaluation import compute_metrics, evaluate_fruit_level
from coco.features import extract_log_mel
from coco.preprocessing import preprocess_file


def _send_cmd_json(ser: serial.Serial, cmd: str, expected_cmd: str | None = None, timeout_s: float = 10.0) -> dict[str, Any]:
    ser.reset_input_buffer()
    payload = (cmd.strip() + "\n").encode("ascii")
    # Write in 2 KB chunks to avoid overflowing USB-Serial/JTAG host buffer
    chunk_sz = 2048
    for off in range(0, len(payload), chunk_sz):
        ser.write(payload[off : off + chunk_sz])
        ser.flush()
    t0 = time.perf_counter()
    while (time.perf_counter() - t0) < timeout_s:
        raw = ser.readline()
        if not raw:
            continue
        line = raw.decode("utf-8", errors="replace").strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if expected_cmd is None or obj.get("cmd") == expected_cmd or ("ok" in obj and expected_cmd not in ("INFO", "BENCH", "PING")):
            return obj
    raise TimeoutError(f"Timed out waiting for JSON response to {cmd[:32]!r}")


def run_hil_verification(
    port: str = "COM5",
    baud: int = 115200,
    config_path: str = "configs/default.yaml",
    tflite_path: str = "artifacts/model_int8.tflite",
    out_json: str | None = "reports/esp32s3_hil_results.json",
    bench_iters: int = 300,
) -> dict[str, Any]:
    cfg = PipelineConfig.from_yaml(config_path)
    class_names = cfg.class_names()

    df = discover_dataset(cfg.paths.metadata_csv, cfg.paths.raw_dir, num_classes=cfg.training.num_classes)
    _, _, test_df = group_stratified_split(df, cfg.split)
    verify_no_group_leakage([test_df])

    # Load Python TFLite int8 interpreter for bit-exact comparison
    interp = tf.lite.Interpreter(model_path=str(tflite_path))
    interp.allocate_tensors()
    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]
    in_scale, in_zp = in_det["quantization"]
    out_scale, out_zp = out_det["quantization"]

    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = 1.0
    ser.dtr = True
    ser.rts = False
    ser.open()
    time.sleep(0.4)

    try:
        ping = _send_cmd_json(ser, "PING", expected_cmd="PING", timeout_s=5.0)
        info = _send_cmd_json(ser, "INFO", expected_cmd="INFO", timeout_s=5.0)
        profile = _send_cmd_json(ser, "PROFILE", expected_cmd="PROFILE", timeout_s=5.0)
        bench = _send_cmd_json(ser, f"BENCH {bench_iters}", expected_cmd="BENCH", timeout_s=45.0)

        py_q_outs: list[np.ndarray] = []
        hw_int8_q_outs: list[np.ndarray] = []
        hw_wave_probs: list[np.ndarray] = []
        py_probs_list: list[np.ndarray] = []
        infer_latencies_us: list[float] = []
        wave_mel_latencies_us: list[float] = []
        wave_inf_latencies_us: list[float] = []

        y_true = test_df["label"].to_numpy(dtype=np.int64)
        fruits = test_df["coconut_id"].to_numpy(dtype=str)

        for _, row in test_df.iterrows():
            w = preprocess_file(row["filepath"], cfg=cfg.audio)
            mel = extract_log_mel(w, sr=cfg.audio.sample_rate, cfg=cfg.features)

            q_in = np.clip(np.round(mel[np.newaxis, ..., np.newaxis] / in_scale + in_zp), -128, 127).astype(np.int8)
            interp.set_tensor(in_det["index"], q_in)
            interp.invoke()
            py_q = interp.get_tensor(out_det["index"])[0].astype(np.int32)
            py_p = (py_q.astype(np.float32) - out_zp) * out_scale
            py_q_outs.append(py_q)
            py_probs_list.append(py_p)

            # 1) Direct int8 tensor HIL inference on ESP32-S3
            hex_in = q_in.tobytes().hex()
            r_int8 = _send_cmd_json(ser, f"INFER_INT8 {hex_in}", expected_cmd="INFER_INT8", timeout_s=5.0)
            if not r_int8.get("ok"):
                raise RuntimeError(f"ESP32 INFER_INT8 failed: {r_int8}")
            hw_q = np.asarray(r_int8["q_out"][: len(class_names)], dtype=np.int32)
            hw_int8_q_outs.append(hw_q)
            infer_latencies_us.append(float(r_int8["infer_us"]))

            # 2) Full Q15 waveform -> on-device C++ esp-dsp Log-Mel + ESP-NN TFLite Micro inference
            pcm_i16 = np.clip(np.round(w[:3200] * 32767.0), -32767, 32767).astype("<i2")
            hex_wave = pcm_i16.tobytes().hex()
            r_wave = _send_cmd_json(ser, f"INFER_WAVE {hex_wave}", expected_cmd="INFER_WAVE", timeout_s=8.0)
            if not r_wave.get("ok"):
                raise RuntimeError(f"ESP32 INFER_WAVE failed: {r_wave}")
            hw_wave_probs.append(np.asarray(r_wave["probs"][: len(class_names)], dtype=np.float32))
            wave_mel_latencies_us.append(float(r_wave["mel_us"]))
            wave_inf_latencies_us.append(float(r_wave["infer_us"]))
    finally:
        ser.close()

    py_q_arr = np.stack(py_q_outs, axis=0)
    hw_q_arr = np.stack(hw_int8_q_outs, axis=0)
    py_probs = np.stack(py_probs_list, axis=0)
    hw_e2e_probs = np.stack(hw_wave_probs, axis=0)

    q_abs_diff = np.abs(py_q_arr - hw_q_arr)
    py_preds = np.argmax(py_q_arr, axis=1)
    hw_int8_preds = np.argmax(hw_q_arr, axis=1)
    hw_e2e_preds = np.argmax(hw_e2e_probs, axis=1)

    hw_int8_metrics = compute_metrics(y_true, hw_int8_preds, class_names)
    hw_e2e_metrics = compute_metrics(y_true, hw_e2e_preds, class_names)
    hw_e2e_fruit = evaluate_fruit_level(fruits, y_true, hw_e2e_probs, class_names)
    py_fruit = evaluate_fruit_level(fruits, y_true, py_probs, class_names)

    result = {
        "port": port,
        "ping": ping,
        "device_info": info,
        "layer_profile": profile,
        "on_device_bench": bench,
        "hil_test_samples": int(len(test_df)),
        "hil_test_fruits": int(test_df["coconut_id"].nunique()),
        "int8_kernel_parity": {
            "exact_zero_lsb_sample_rate": float(np.mean(np.max(q_abs_diff, axis=1) == 0)),
            "within_1_lsb_sample_rate": float(np.mean(np.max(q_abs_diff, axis=1) <= 1)),
            "max_lsb_diff": int(np.max(q_abs_diff)),
            "mean_lsb_diff": float(np.mean(q_abs_diff)),
            "prediction_agreement_vs_python_tflite": float(np.mean(py_preds == hw_int8_preds)),
            "infer_us_mean": round(float(np.mean(infer_latencies_us)), 2),
            "infer_us_p50": round(float(np.median(infer_latencies_us)), 2),
            "infer_us_p99": round(float(np.percentile(infer_latencies_us, 99)), 2),
        },
        "end_to_end_on_chip_dsp_plus_cnn": {
            "prediction_agreement_vs_python_pipeline": float(np.mean(py_preds == hw_e2e_preds)),
            "tap_accuracy": round(float(hw_e2e_metrics["accuracy"]), 4),
            "tap_macro_f1": round(float(hw_e2e_metrics["macro_f1"]), 4),
            "fruit_accuracy": round(float(hw_e2e_fruit["accuracy"]), 4),
            "fruit_macro_f1": round(float(hw_e2e_fruit["macro_f1"]), 4),
            "python_fruit_accuracy": round(float(py_fruit["accuracy"]), 4),
            "python_fruit_macro_f1": round(float(py_fruit["macro_f1"]), 4),
            "on_chip_mel_us_mean": round(float(np.mean(wave_mel_latencies_us)), 2),
            "on_chip_infer_us_mean": round(float(np.mean(wave_inf_latencies_us)), 2),
        },
        "hw_int8_metrics": hw_int8_metrics,
        "hw_e2e_metrics": hw_e2e_metrics,
        "hw_e2e_fruit_metrics": hw_e2e_fruit,
    }

    if out_json:
        p = Path(out_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify & benchmark CoCo model on physical ESP32-S3 via Serial HIL.")
    parser.add_argument("--port", type=str, default="COM5")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--config", type=str, default="configs/default.yaml")
    parser.add_argument("--model", type=str, default="artifacts/model_int8.tflite")
    parser.add_argument("--out", type=str, default="reports/esp32s3_hil_results.json")
    parser.add_argument("--iters", type=int, default=300)
    args = parser.parse_args()

    res = run_hil_verification(
        port=args.port,
        baud=args.baud,
        config_path=args.config,
        tflite_path=args.model,
        out_json=args.out,
        bench_iters=args.iters,
    )
    info = res["device_info"]
    bench = res["on_device_bench"]
    par = res["int8_kernel_parity"]
    e2e = res["end_to_end_on_chip_dsp_plus_cnn"]
    print("=== ESP32-S3 HARDWARE-IN-THE-LOOP REPORT ===")
    print(f"  Chip: {info['chip']} rev {info['rev']} @ {info['cpu_mhz']} MHz | Model: {info['model_bytes']} B | Arena used: {info['arena_used_bytes']} B | Free SRAM: {info.get('free_sram')} B | Weights in SRAM: {info.get('weights_in_sram')}")
    print(f"  Timings ({bench['iters']} iters): Preprocess={bench['preprocess_us']:.1f} us | Mel(SIMD)={bench['mel_us']:.1f} us | Infer(ESP-NN)={bench['infer_us']:.1f} us | Total={bench['total_ms']:.3f} ms")
    if res.get("layer_profile", {}).get("ok"):
        lp = res["layer_profile"]["layers"]
        summary_ops = ", ".join(f"{l['op']}:{l['us']:.0f}us" for l in lp)
        print(f"  Per-Layer Profile: {summary_ops}")
    print(f"  Int8 Parity ({res['hil_test_samples']} test taps): agreement={par['prediction_agreement_vs_python_tflite']*100:.2f}% | <=1 LSB={par['within_1_lsb_sample_rate']*100:.2f}% (max diff={par['max_lsb_diff']} LSB)")
    print(f"  On-Chip DSP+CNN E2E: Tap Acc={e2e['tap_accuracy']:.4f} F1={e2e['tap_macro_f1']:.4f} | Fruit Acc={e2e['fruit_accuracy']:.4f} F1={e2e['fruit_macro_f1']:.4f} | vs Python agreement={e2e['prediction_agreement_vs_python_pipeline']*100:.2f}%")


if __name__ == "__main__":
    main()
