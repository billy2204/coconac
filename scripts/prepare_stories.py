"""Generate an untracked C++ translation unit for Stories260K. Run before Arduino builds."""

from pathlib import Path
import argparse
import hashlib
import struct
import urllib.request

ROOT = "https://huggingface.co/karpathy/tinyllamas/resolve/0bd21da7698eaf29a0d7de3992de8a46ef624add/stories260K/"
SHA = {
    "stories260K.bin": "b0a507e7ad0f626624f17112325e66691f9076d622e1d3274d103d00299f2696",
    "tok512.bin": "037cb335abb25d1fa9e8ecae30ed2a3a8ace9302862ebcdc05d51a6bbb10c312",
}


def get(cache, name):
    cache.mkdir(exist_ok=True, parents=True)
    path = cache / name
    if path.exists():
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(ROOT + name, timeout=45) as f:
            data = f.read(1100000)
    if hashlib.sha256(data).hexdigest() != SHA[name]:
        raise ValueError("Invalid model data: " + name)
    if not path.exists():
        path.write_bytes(data)
    return data


def export(cache, dest):
    model = get(cache, "stories260K.bin")
    tokenizer = get(cache, "tok512.bin")
    assert struct.unpack_from("<7i", model) == (64, 172, 5, 8, 4, 512, 512)
    # Drop the legacy precomputed RoPE tables. Frequencies are computed on chip.
    weight = list(struct.iter_unpack("<f", model[28 : -4096 * 4]))
    assert len(weight) == 260032
    pos = 4
    vocab = []
    for i in range(512):
        score, length = struct.unpack_from("<fi", tokenizer, pos)
        pos += 8
        token = tokenizer[pos : pos + length]
        pos += length
        if i >= 259:
            assert score == 259 - i and length <= 7 and b"\0" not in token
            vocab.append('"' + "".join(f"\\{b:03o}" for b in token) + '"')
    assert pos == len(tokenizer)
    with dest.open("w") as out:
        out.write(
            "// Stories260K, MIT. See docs/tinyllamas-LICENSE.txt\nnamespace tiny {\n"
        )
        out.write("alignas(16) extern const float weights[] = {\n")
        for i in range(0, len(weight), 8):
            out.write(",".join(v.hex() + "f" for (v,) in weight[i : i + 8]) + ",\n")
        out.write(
            "};\nextern const char pieces[253][8] = {\n"
            + ",\n".join(vocab)
            + "\n};\n}\n"
        )
    print(len(weight), "FP32 parameters")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    export(args.cache, args.output)
