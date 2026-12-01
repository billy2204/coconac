"""Conversion checks for each new architecture, including depthwise and residual ops."""

import numpy as np
import pytest
import tensorflow as tf

from coco.export_tflite import (
    export_tflite_float32,
    export_tflite_int8,
    run_tflite_inference,
)
from coco.models.alternatives import build_alternative


@pytest.mark.parametrize(
    "architecture", ["spectral_mlp", "depthwise_cnn", "residual_cnn"]
)
def test_alternative_float_and_integer_export(architecture, tmp_path):
    previous = tf.config.experimental.tensor_float_32_execution_enabled()
    tf.config.experimental.enable_tensor_float_32_execution(False)
    try:
        tf.keras.utils.set_random_seed(21)
        x = np.random.default_rng(21).normal(-7, 3, (8, 40, 20, 1)).astype(np.float32)
        model = build_alternative(architecture, input_mean=-7, input_std=3)
        expected = model(x, training=False).numpy()
        float_path = export_tflite_float32(model, tmp_path / "float.tflite")
        actual, _ = run_tflite_inference(float_path, x)
        np.testing.assert_allclose(actual, expected, atol=1e-5)
        int_path = export_tflite_int8(
            model, x, tmp_path / "int8.tflite", num_rep_samples=len(x)
        )
        interpreter = tf.lite.Interpreter(model_path=str(int_path))
        interpreter.allocate_tensors()
        assert interpreter.get_input_details()[0]["dtype"] == np.int8
        assert interpreter.get_output_details()[0]["dtype"] == np.int8
        assert not any(
            np.issubdtype(d["dtype"], np.floating)
            for d in interpreter.get_tensor_details()
        )
        quantized, _ = run_tflite_inference(int_path, x)
        assert quantized.shape == (8, 3)
        assert np.isfinite(quantized).all()
        assert np.max(np.abs(quantized - expected)) < 0.05
    finally:
        tf.config.experimental.enable_tensor_float_32_execution(previous)


def test_invalid_architecture_and_normalization():
    with pytest.raises(ValueError, match="architecture"):
        build_alternative("unknown")
    for scale in (0, -1, np.nan, np.inf):
        with pytest.raises(ValueError, match="scale"):
            build_alternative("spectral_mlp", input_std=scale)
