"""Restore the deployed chat tensors without committing intermediate checkpoints."""

from pathlib import Path
import json, hashlib

try:
    from .pack_chat import pack
except ImportError:
    from pack_chat import pack


def restore(output):
    root = Path("artifacts/ota")
    meta = json.loads((root / "chat-1507.json").read_text())
    package = (root / meta["file"]).read_bytes()
    if hashlib.sha256(package).hexdigest() != meta["sha256"]:
        raise ValueError("Incorrect signed firmware")
    start = meta["offset"]
    data = package[start : start + meta["bytes"]]
    if hashlib.sha256(data).hexdigest() != meta["tensors_sha256"]:
        raise ValueError("Invalid chat tensor block")
    pack(data, meta["vocab"], output)


if __name__ == "__main__":
    import sys

    restore(Path(sys.argv[1]))
