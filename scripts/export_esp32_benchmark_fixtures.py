"""Export frozen int8 verification vectors for the ESP32-S3 benchmark.

Run on the Windows/WSL workstation after the ensemble model changes.
"""
from pathlib import Path

import numpy as np
import tensorflow as tf

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "artifacts/ensemble/model_int8.tflite"
VECTORS = ROOT / "artifacts/ensemble/verification_vectors.npz"
OUTPUT = ROOT / "firmware/esp32s3_benchmark/fixtures.h"


def main() -> None:
    vectors = np.load(VECTORS)["inputs"]
    interpreter = tf.lite.Interpreter(
        model_path=str(MODEL),
        experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_REF,
    )
    interpreter.allocate_tensors()
    input_detail = interpreter.get_input_details()[0]
    output_detail = interpreter.get_output_details()[0]
    scale, zero = input_detail["quantization"]
    quantized = np.clip(np.rint(vectors / scale + zero), -128, 127).astype(np.int8)
    if quantized.shape != (6, 40, 20, 1):
        raise ValueError(f"Unexpected input shape: {quantized.shape}")
    outputs = []
    for sample in quantized:
        interpreter.set_tensor(input_detail["index"], sample[np.newaxis])
        interpreter.invoke()
        outputs.append(interpreter.get_tensor(output_detail["index"])[0].tolist())
    if any(len(row) != 3 for row in outputs):
        raise ValueError("Expected three int8 class scores")
    with OUTPUT.open("w") as handle:
        handle.write("#pragma once\n#include <stdint.h>\nstatic const int8_t kInputs[6][800] = {\n")
        for sample in quantized.reshape(6, 800):
            handle.write("{" + ",".join(map(str, sample.tolist())) + "},\n")
        handle.write("};\nstatic const int8_t kExpected[6][3] = {\n")
        for row in outputs:
            handle.write("{" + ",".join(map(str, row)) + "},\n")
        handle.write("};\n")
    print(f"Wrote {OUTPUT} with {len(outputs)} vectors")


if __name__ == "__main__":
    main()
