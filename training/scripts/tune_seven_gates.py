"""Select conservative thresholds on the seven-fruit development captures."""

import argparse
import json
from pathlib import Path

import numpy as np

from scripts.compare_seven_gates import load, native


def optimize(root):
    offsets = []
    rows, x = load(root, offsets=offsets)
    fruit = np.array([r[0] for r in rows])
    kind = np.array([r[1] for r in rows])
    actual = np.array([r[2] for r in rows])
    selected = kind == "selected"
    other = kind == "unmatched"
    extra = kind == "extra"
    near = np.asarray(offsets) <= 40
    # Preserve the original 10 ms matches in the numerator. A nearby unpaired
    # event does not receive credit and remains separately visible in the report.
    probes = {
        (i / 1000, -j / 4): (i / 1000, -j / 4, True)
        for i in range(550, 99, -25)
        for j in range(16, 25)
    }
    supported, decisions = native(x, probes)
    if not np.array_equal(decisions[0.55, -4], actual):
        raise ValueError("UART control mismatch")
    if selected.sum() != 125 or other.sum() != 36 or extra.sum() != 32:
        raise ValueError("Expected verified 7-fruit corpus")

    def best(mask):
        candidates = []
        for (mid, floor), ok in decisions.items():
            add = ok & ~actual & mask
            if np.any(add & ((other & ~near) | ~supported)):
                continue
            counts = np.bincount(fruit[mask & selected & ok & supported], minlength=8)
            rank = (
                int(min(counts[np.unique(fruit[mask])])),
                int(counts.sum()),
                -int(sum(add & other)),
                mid,
                floor,
            )
            candidates.append((rank, (mid, floor)))
        return max(candidates)[1]

    def view(key, mask):
        ok = decisions[key] & mask
        hit = selected & ok
        return dict(
            mid=key[0],
            floor=key[1],
            hits=int(hit.sum()),
            by_fruit=np.bincount(fruit[hit], minlength=8)[1:].tolist(),
            supported=int(sum(hit & supported)),
            extra=int(sum(extra & ok)),
            unmatched=int(sum(ok & other)),
            added_offsets_ms=[float(d) for d in np.asarray(offsets)[ok & other & ~actual]],
        )

    all_rows = fruit > 0
    winner = best(all_rows)
    return dict(
        grid=len(probes),
        baseline=view((0.55, -4), all_rows),
        winner=view(winner, all_rows),
        hold_one_out=[view(best(fruit != i), fruit == i) for i in range(1, 8)],
        strict_alternative=view((0.4, winner[1]), all_rows),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(optimize(parser.parse_args().root), indent=2))
