"""Regression checks for portable normalization and integer-only spectral CNN."""

import numpy as np
import pytest
import tensorflow as tf

from coco.export_tflite import (
    export_tflite_float32,
    export_tflite_int8,
    run_tflite_inference,
)
from coco.models.cnn import build_small_cnn


@pytest.mark.parametrize("head", ["spectral", "frequency"])
def test_spectral_head_normalization_and_integer_export(tmp_path, head):
    # Compare actual float32 kernels; CUDA TF32 has lower mantissa precision.
    tf.config.experimental.enable_tensor_float_32_execution(False)
    tf.keras.utils.set_random_seed(12)
    x = np.random.default_rng(12).normal(-7, 4, (12, 40, 20, 1)).astype(np.float32)
    model = build_small_cnn(head=head, input_mean=-7, input_std=4)
    normalized = tf.keras.Model(
        model.input, model.get_layer("input_normalization").output
    )(x).numpy()
    np.testing.assert_allclose(normalized, (x + 7) / 4, atol=1e-6)
    p = model(x, training=False).numpy()
    fp = export_tflite_float32(model, tmp_path / "fp.tflite")
    actual, _ = run_tflite_inference(fp, x)
    np.testing.assert_allclose(actual, p, atol=1e-5)
    ip = export_tflite_int8(model, x, tmp_path / "int8.tflite", num_rep_samples=12)
    interpreter = tf.lite.Interpreter(model_path=str(ip))
    interpreter.allocate_tensors()
    assert interpreter.get_input_details()[0]["dtype"] == np.int8
    assert interpreter.get_output_details()[0]["dtype"] == np.int8
    assert not any(
        np.issubdtype(d["dtype"], np.floating) for d in interpreter.get_tensor_details()
    )
    quantized, _ = run_tflite_inference(ip, x)
    assert np.isfinite(quantized).all()
    assert np.max(np.abs(quantized - p)) < 0.05
    assert ip.stat().st_size < 100 * 1024


def test_invalid_head_and_scale():
    with pytest.raises(ValueError):
        build_small_cnn(head="unknown")
    with pytest.raises(ValueError):
        build_small_cnn(input_std=0)


def test_invalid_calibration_samples(tmp_path):
    model = build_small_cnn()
    with pytest.raises(ValueError, match="at least one"):
        export_tflite_int8(model, np.empty((0, 40, 20, 1)), tmp_path / "empty.tflite")
    with pytest.raises(ValueError, match="finite"):
        export_tflite_int8(
            model, np.full((1, 40, 20, 1), np.nan), tmp_path / "nan.tflite"
        )
