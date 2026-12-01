"""TFLite float32 and full-integer int8 export, verification, and C-array generation."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import numpy as np
import tensorflow as tf


def export_tflite_float32(model: tf.keras.Model, out_path: str | Path) -> Path:
    """Convert a Keras model to float32 TFLite flatbuffer."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    tflite_bytes = converter.convert()
    out.write_bytes(tflite_bytes)
    return out


def export_tflite_int8(
    model: tf.keras.Model,
    X_rep: np.ndarray,
    out_path: str | Path,
    num_rep_samples: int = 200,
    seed: int = 42,
) -> Path:
    """Convert a Keras model to full-integer int8 TFLite with representative dataset."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    if num_rep_samples < 1 or len(X_rep) == 0:
        raise ValueError("Quantization needs at least one training calibration sample")
    if not np.isfinite(X_rep).all():
        raise ValueError("Calibration samples must be finite")
    rng = np.random.default_rng(seed)
    n = min(num_rep_samples, len(X_rep))
    indices = (
        rng.choice(len(X_rep), size=n, replace=False)
        if n < len(X_rep)
        else np.arange(n)
    )
    rep_data = X_rep[indices].astype(np.float32)

    def representative_dataset():
        for sample in rep_data:
            yield [sample[np.newaxis, ...]]

    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = representative_dataset
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    tflite_bytes = converter.convert()
    out.write_bytes(tflite_bytes)
    return out


def run_tflite_inference(
    tflite_path: str | Path,
    X: np.ndarray,
) -> tuple[np.ndarray, float]:
    """Run TFLite inference on X and return (dequantized_probs, avg_latency_ms)."""
    interpreter = tf.lite.Interpreter(model_path=str(tflite_path))
    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()[0]
    output_details = interpreter.get_output_details()[0]

    in_dtype = input_details["dtype"]
    in_scale, in_zp = input_details["quantization"]
    out_dtype = output_details["dtype"]
    out_scale, out_zp = output_details["quantization"]

    preds = []
    t0 = time.perf_counter()
    for sample in X:
        x_batch = sample[np.newaxis, ...].astype(np.float32)
        if in_dtype == np.int8:
            q = np.round(x_batch / in_scale + in_zp)
            x_in = np.clip(q, -128, 127).astype(np.int8)
        elif in_dtype == np.uint8:
            q = np.round(x_batch / in_scale + in_zp)
            x_in = np.clip(q, 0, 255).astype(np.uint8)
        else:
            x_in = x_batch

        interpreter.set_tensor(input_details["index"], x_in)
        interpreter.invoke()
        y_out = interpreter.get_tensor(output_details["index"])[0]

        if out_dtype in (np.int8, np.uint8) and out_scale > 0:
            y_float = (y_out.astype(np.float32) - out_zp) * out_scale
        else:
            y_float = y_out.astype(np.float32)
        preds.append(y_float)

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    avg_ms = elapsed_ms / max(1, len(X))
    return np.asarray(preds, dtype=np.float32), float(avg_ms)


def inspect_tflite_model(tflite_path: str | Path) -> dict[str, Any]:
    """Inspect TFLite model tensors to estimate flash size and activation RAM upper bound."""
    interpreter = tf.lite.Interpreter(model_path=str(tflite_path))
    interpreter.allocate_tensors()

    total_activation_bytes = 0
    max_tensor_bytes = 0
    num_tensors = 0

    for detail in interpreter.get_tensor_details():
        num_tensors += 1
        shape = detail.get("shape", [])
        dtype = np.dtype(detail["dtype"])
        nbytes = (
            int(np.prod(shape)) * dtype.itemsize if len(shape) > 0 else dtype.itemsize
        )
        # Check whether tensor holds static model weights (constant buffer in flatbuffer)
        name = str(detail.get("name", ""))
        is_weight_or_const = any(
            tok in name.lower()
            for tok in ("pseudo_qconst", "const", "kernel", "bias", "readvariableop")
        )
        if not is_weight_or_const and len(shape) >= 2 and int(shape[0]) == 1:
            total_activation_bytes += nbytes
            max_tensor_bytes = max(max_tensor_bytes, nbytes)

    return {
        "file_bytes": Path(tflite_path).stat().st_size,
        "file_kb": round(Path(tflite_path).stat().st_size / 1024.0, 2),
        "num_tensors": num_tensors,
        "activation_upper_bound_kb": round(total_activation_bytes / 1024.0, 2),
        "largest_activation_kb": round(max_tensor_bytes / 1024.0, 2),
    }


def compare_keras_and_tflite(
    keras_probs: np.ndarray,
    tflite_probs: np.ndarray,
) -> dict[str, float]:
    """Compare Keras float outputs against TFLite outputs."""
    keras_preds = np.argmax(keras_probs, axis=1)
    tflite_preds = np.argmax(tflite_probs, axis=1)
    agreement = float(np.mean(keras_preds == tflite_preds))
    mae = float(np.mean(np.abs(keras_probs - tflite_probs)))
    max_abs_diff = float(np.max(np.abs(keras_probs - tflite_probs)))
    return {
        "prediction_agreement": agreement,
        "prob_mae": mae,
        "prob_max_abs_diff": max_abs_diff,
    }


def export_c_array(
    tflite_path: str | Path,
    header_path: str | Path,
    source_path: str | Path,
    symbol_name: str = "g_coco_model_data",
) -> dict[str, Any]:
    """Convert .tflite binary into C header/source arrays for ESP-IDF TFLite Micro."""
    data = Path(tflite_path).read_bytes()
    header = Path(header_path)
    source = Path(source_path)
    header.parent.mkdir(parents=True, exist_ok=True)
    source.parent.mkdir(parents=True, exist_ok=True)

    guard = f"{symbol_name.upper()}_H_"
    header_code = (
        f"#ifndef {guard}\n"
        f"#define {guard}\n\n"
        "#include <cstdint>\n\n"
        f"extern const unsigned char {symbol_name}[];\n"
        f"extern const unsigned int {symbol_name}_len;\n\n"
        f"#endif  // {guard}\n"
    )

    hex_lines = []
    for i in range(0, len(data), 12):
        chunk = ", ".join(f"0x{b:02x}" for b in data[i : i + 12])
        hex_lines.append(f"    {chunk}")
    bytes_body = ",\n".join(hex_lines)

    source_code = (
        f'#include "{header.name}"\n\n'
        f"alignas(16) const unsigned char {symbol_name}[] = {{\n"
        f"{bytes_body}\n"
        "};\n"
        f"const unsigned int {symbol_name}_len = {len(data)};\n"
    )

    header.write_text(header_code, encoding="utf-8")
    source.write_text(source_code, encoding="utf-8")
    return {"bytes": len(data), "kb": len(data) / 1024.0}
