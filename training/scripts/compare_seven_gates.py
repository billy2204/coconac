"""Offline, fixed-candidate ablations of the live ESP32 tap gate on paired recordings."""

import argparse
import json
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from scripts.features import logmel
from scripts.paired_peaks import extract
from scripts.prepare_field_dataset import cut

FW = Path(__file__).resolve().parents[2] / "hardware/firmware/esp32s3_resume"
# A tuple is (low-mid minimum, spectral floor, attack/ring range required).
PROBES = {
    "original": (0.55, -4, True),
    "mid40": (0.40, -4, True),
    "mid40_floor5": (0.40, -5, True),
    "mid35": (0.35, -4, True),
    "mid30": (0.30, -4, True),
    "mid30_floor5": (0.30, -5, True),
    "mid20": (0.20, -4, True),
    "no_mid": (0, -4, True),
    "no_floor": (0.55, None, True),
    "no_ratio": (0.55, -4, False),
    "no_mid_floor5": (0, -5, True),
    "no_mid_floor6": (0, -6, True),
    "no_mid_or_floor": (0, None, True),
    "contrast_only": (0, None, False),
}
GATE = re.compile(r"AUTOGATE accepted=([01]) score=([-.\d]+).*?onset=(\d+) noise=([\d.e+-]+)")


def load(root, *, offsets=None):
    rows, frames = [], []
    for path in sorted(root.glob("*/selection.json")):
        meta = json.loads(path.read_text())
        events = {}
        for category in ("selected", "extra"):
            for e in meta[category]:
                key = (e["source"], e["onset"])
                if key in events:
                    raise ValueError("Duplicate annotation")
                events[key] = (category, e)
        seen = set()
        for src in sorted({s for s, i in events}):
            folder = path.parent / src
            info = json.loads((folder / "fruit.json").read_text())
            if info["fruit_id"] != meta["fruit_id"]:
                raise ValueError("Wrong fruit")
            _, xf, _, _ = extract(folder)
            log = (folder / "uart.log").read_text()
            for acc, score, absolute, noise in GATE.findall(log):
                pos = int(absolute) - info["esp_first_sample"]
                key = (src, pos)
                x = cut(xf, pos)
                if x is None or np.max(abs(x)) == 0:
                    if key in events:
                        raise ValueError("Bad selected window")
                    continue
                if key in seen:
                    raise ValueError("Repeated UART onset")
                seen.add(key)
                kind, event = events.get(key, ("unmatched", None))
                if event and ((event["counted"] and not int(acc)) or float(score) != event["gate"]):
                    raise ValueError("UART label mismatch")
                if offsets is not None:
                    delta = min(abs(i - pos) for source, i in events if source == src)
                    offsets.append(delta / 16)
                rows.append(
                    (int(path.parent.name), kind, bool(int(acc)), bool(event and event["counted"]))
                )
                f = logmel(x / np.max(abs(x)))
                frames.append(np.r_[float(score), float(noise), x, f.ravel()])
        for key, (kind, e) in events.items():
            if key not in seen and (e["gate"] is not None or e["counted"]):
                raise ValueError("Missing gate")
    return rows, np.asarray(frames, dtype="<f4")


def native(frames, probes=None):
    if probes is None:
        probes = PROBES
    text = [
        '#include "tap_gate.h"',
        '#include "auto_session.h"',
        "#include <cstdio>",
        "using namespace coco_live;",
        "constexpr GateLimits gates[] = {",
    ]
    for mid, floor, ratio in probes.values():
        score = "-INFINITY" if floor is None else f"{floor:.4f}f"
        text.append(f"{{{mid:.4f}f,{score},{str(ratio).lower()}}},")
    text += [
        "};",
        "int main(){float v[4002]; while(fread(v,sizeof(float),4002,stdin)==4002){",
        "putchar(acceptAutoTap(v[0],v+2,v[1],v+3202,kGate1803));",
        "putchar(coco_auto::profileDistance(v+3202)<=coco_auto::kMaxMse);",
        "for(auto limits:gates) putchar(acceptAutoTap(v[0],v+2,v[1],v+3202,limits));",
        "}}",
    ]
    with tempfile.TemporaryDirectory() as folder:
        cpp = Path(folder) / "test.cpp"
        cpp.write_text("\n".join(text))
        exe = Path(folder) / "test"
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-O2",
                "-ffp-contract=off",
                "-I",
                str(FW),
                str(cpp),
                "-o",
                str(exe),
            ],
            check=True,
        )
        result = subprocess.check_output([exe], input=frames.tobytes())
    matrix = (
        np.frombuffer(result, dtype=np.uint8).reshape(len(frames), len(probes) + 2).astype(bool)
    )
    if not np.array_equal(matrix[:, 0], matrix[:, 2]):
        raise ValueError("Control mismatch")
    return matrix[:, 1], dict(zip(probes, matrix[:, 2:].T))


def compare(root):
    rows, frames = load(root)
    fruit = np.array([r[0] for r in rows])
    kind = np.array([r[1] for r in rows])
    actual = np.array([r[2] for r in rows])
    in_range, conditions = native(frames)
    chosen = kind == "selected"
    other = kind == "unmatched"
    if chosen.sum() != 125 or len(set(fruit)) != 7:
        raise ValueError("Expected the completed 20261218 seven-fruit corpus")
    if not np.array_equal(conditions["original"], actual):
        raise ValueError("Gate reconstruction disagrees with UART")
    report = dict(
        candidates=dict(Counter(kind.tolist())),
        selected_uart_taps=sum(r[3] for r in rows if r[1] == "selected"),
        cases={},
    )
    for name, ok in [("uart", actual), *conditions.items(), ("bypass", np.ones_like(actual))]:
        report["cases"][name] = dict(
            hits=int(sum(ok & chosen)),
            by_fruit=np.bincount(fruit[ok & chosen], minlength=8)[1:].tolist(),
            hits_in_range=int(sum(ok & chosen & in_range)),
            unmatched=int(sum(ok & other)),
            unmatched_in_range=int(sum(ok & other & in_range)),
            unmatched_added=int(sum(ok & other & ~actual)),
            differences=int(sum((ok != actual) & chosen)),
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(compare(parser.parse_args().root), indent=2))
