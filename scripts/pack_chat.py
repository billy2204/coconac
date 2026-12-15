"""Pack a CoCo chat checkpoint for compilation. FP16 storage, FP32 inference."""

import hashlib
import json
import struct
import sys
from pathlib import Path
import numpy as np

N = 1271424


def pack(data, vocab, output):
    assert len(data) == N * 2
    assert np.isfinite(np.frombuffer(data, dtype="<f2")).all()
    first = 5 + len(vocab["source"])
    end = first + len(vocab["target"])
    assert end <= 1280
    with output.open("w") as out:
        out.write(
            "#include <stdint.h>\nnamespace tiny {\nalignas(16) extern const uint16_t packed[] = {\n"
        )
        for row in struct.iter_unpack("<16H", data):
            out.write(",".join(map(str, row)) + ",\n")
        out.write("};\nextern const char *const viWords[1280]={\n")
        out.write(
            ",\n".join(
                json.dumps(t, ensure_ascii=False)
                for t in [""] * 5 + vocab["source"] + vocab["target"]
            )
        )
        out.write(
            "};\nextern const int viStart="
            + str(first)
            + ", viEnd="
            + str(end)
            + ";\n}\n"
        )


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    words = json.loads((folder / "vi.json").read_text())
    data = np.fromfile(folder / "vi.bin", dtype="<f4").astype("<f2").tobytes()
    (folder / "chat.fp16").write_bytes(data)
    print(hashlib.sha256(data).hexdigest())
    pack(data, words, folder / "chat_weights.cpp")
