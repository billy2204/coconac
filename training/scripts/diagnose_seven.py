"""Attribute missed aligned strokes using UART and replayed S3 gate checks."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np

from scripts.features import logmel
from scripts.paired_peaks import extract
from scripts.prepare_field_dataset import cut


def reason(event, x, noise):
    if event["counted"]:
        return "counted"
    score = event["gate"]
    if score is None:
        return "no_gate_record"
    if score < -4.0:
        return "score"
    peak = max(np.mean(x[i : i + 80] ** 2) for i in range(160, 801, 16))
    tail = np.mean(x[1600:] ** 2)
    strict = score < -2.2
    if peak < (32 if strict else 24) ** 2 * noise**2:
        return "noise"
    if peak < (12 if strict else 6) ** 2 * tail:
        return "tail"
    if strict:
        power = np.exp(logmel(x / max(abs(x))))
        ring = power[:, 3:7].sum()
        attack = power[:, :6].sum()
        if power[2:11, 3:7].sum() < 0.55 * ring:
            return "low_mid"
        if not 4 * ring <= attack <= 250 * ring:
            return "attack_ring"
    return "unresolved"


def audit(root):
    total, by_group = Counter(), {}
    for path in sorted(root.glob("*/selection.json")):
        selection = json.loads(path.read_text())
        stats = Counter()
        prev = None
        for event in selection["selected"]:
            folder = path.parent / event["source"]
            if folder != prev:
                _, xf, _, _ = extract(folder)
                start = json.loads((folder / "fruit.json").read_text())["esp_first_sample"]
                log = (folder / "uart.log").read_text()
                noise = {
                    int(i) - start: float(n)
                    for i, n in re.findall(r"AUTOGATE .*?onset=(\d+) noise=([\d.e+-]+)", log)
                }
                prev = folder
            pos = event["onset"]
            stats[reason(event, cut(xf, pos), noise.get(pos, 0.0))] += 1
        by_group[selection["fruit_id"]] = dict(stats)
        total.update(stats)
    return dict(total=dict(total), groups=by_group)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.root), indent=2))
