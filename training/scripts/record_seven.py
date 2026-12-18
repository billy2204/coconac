"""Collect 20 paired hand taps per new fruit, regardless of OLED classification."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from scripts.mic_device import board, input_device
from scripts.paired_peaks import extract
from scripts.record_field_series import ask, record

PLAN = [(f"Non {i}", "premature") for i in range(1, 5)] + [
    (f"Già {i}", "overmature") for i in range(1, 4)
]


def inspect(parent, fruit, label):
    events = []
    for path in sorted(parent.rglob("fruit.json")):
        info = json.loads(path.read_text())
        if info["fruit_id"] != fruit or info["label"] != label:
            raise ValueError("Conflicting fruit IDs")
        try:
            found, *_ = extract(path.parent)
        except ValueError as error:
            print("Review", path.parent, error, flush=True)
            continue
        for entry in found:
            events.append(dict(source=path.parent.relative_to(parent).as_posix(), **entry))
    if len(events) >= 20:
        temp = parent / "selection.tmp"
        temp.write_text(
            json.dumps(
                dict(fruit_id=fruit, label=label, selected=events[:20], extra=events[20:]),
                indent=2,
                allow_nan=False,
            )
            + "\n"
        )
        temp.replace(parent / "selection.json")
    return len(events)


def main(root, mac, mic):
    os.umask(0o077)
    root.mkdir(parents=True, exist_ok=True)
    device = input_device(mic)
    with board(mac) as (port, fw):
        for index, (name, label) in enumerate(PLAN, 1):
            fruit = f"{root.name}-{index:02d}"
            parent = root / f"{index:02d}"
            parent.mkdir(exist_ok=True)
            # Never replace a completed selection if the recorder is resumed.
            saved = parent / "selection.json"
            if saved.exists():
                existing = json.loads(saved.read_text())
                if (
                    existing["fruit_id"] != fruit
                    or existing["label"] != label
                    or len(existing["selected"]) != 20
                ):
                    raise ValueError(f"Conflicting selection for {fruit}")
                continue
            done = inspect(parent, fruit, label)
            print("AUDIT", name, done, flush=True)
            while done < 20:
                left = 20 - done
                text = (
                    f"{name}  ·  Trái {index}/7  ·  {left} cú\n"
                    + ("Đổi sang trái mới. " if not done else "Giữ nguyên trái, thu bổ sung. ")
                    + f"Bấm Thu, đợi 2 giây, gõ liên tục {left} cú, mỗi giây 1 cú. "
                    "Bỏ qua OLED và tiếng bíp. Dừng gõ và chờ hộp thoại tiếp. Hai mic thu 26 giây."
                )
                print("READY", name, left, flush=True)
                if not ask(text):
                    print("Paused", flush=True)
                    return
                port.reset_input_buffer()
                dest = parent / time.strftime("continuous-%H%M%S")
                dest.mkdir()
                meta = dict(
                    fruit_id=fruit,
                    label=label,
                    firmware=fw,
                    session=dest.name,
                    protocol="continuous",
                    requested=left,
                )
                record(port, dest, device, meta, continuous=True)
                done = inspect(parent, fruit, label)
                print("AUDIT", name, done, flush=True)
            print("COMPLETE", name, flush=True)
    print("DONE 7 x 20", flush=True)
    subprocess.run(
        [
            "osascript",
            "-e",
            'display notification "Đã thu xong 7 trái. Dừng gõ." with title "CoCoNac"',
        ]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--mac", required=True)
    parser.add_argument("--mic")
    args = parser.parse_args()
    main(args.root, args.mac, args.mic)
