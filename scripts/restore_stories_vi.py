"""Recover the exact Vietnamese deployment tensors for a rebuild of the sketch."""

from pathlib import Path
import hashlib
import json
import struct
import sys


def restore(dest):
    package = Path("artifacts/ota/CoCo-S3-2026121505.ota.bin").read_bytes()
    if (
        hashlib.sha256(package).hexdigest()
        != "0445f6a6d6fc1b58e8c2611db8cbdee12f8ce65fa3c5926a46033d2311906f5e"
    ):
        raise ValueError("Wrong distribution image")
    start = 128 + 1389216
    data = package[start : start + 4 * 260032]
    if (
        hashlib.sha256(data).hexdigest()
        != "7ad5c3d8c3bbd7b1b7dd29136925cecb4591a4b495b6c374d31efcf572051a44"
    ):
        raise ValueError("Invalid tensor layout")
    vocab = json.loads(Path("artifacts/ota/coco-vi-vocab.json").read_text())
    source, target = vocab["source"], vocab["target"]
    assert len(source) == 220 and len(target) == 210
    with dest.open("w") as out:
        out.write("namespace tiny {\nalignas(16) extern const float viWeights[] = {\n")
        for row in struct.iter_unpack("<8f", data):
            out.write(",".join(v.hex() + "f" for v in row) + ",\n")
        out.write("};\nextern const char *const viWords[512]={\n")
        out.write(
            ",\n".join(
                json.dumps(t, ensure_ascii=False) for t in [""] * 5 + source + target
            )
        )
        out.write("};\nextern const int viStart=225, viEnd=435;\n}\n")


if __name__ == "__main__":
    restore(Path(sys.argv[1]))
