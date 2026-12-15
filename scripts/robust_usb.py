"""Transport checks with mixed cached features. Never use these as labeled fruit."""

import argparse
import json
import time
from pathlib import Path
from verify_resume_hil import Client


def run(c, folder, stage):
    time.sleep(0.45)
    c.s.reset_input_buffer()
    lines = []

    def ask(q):
        c.command(q)
        s = c.line(allow_error=True)
        lines.append([q, s])
        return s

    assert "efuse_mac_raw=c878e48fcba4" in ask("INFO")
    assert ("2026121502" if stage == "before" else "2026121503") in ask("OTA INFO")
    features = (folder / "dual.f32").read_bytes()

    def add(k, n):
        c.payload("ADD", 431, features[3200 * k : 3200 * (k + 1)], n)
        assert c.line() == "OK ADD"

    ask("MICSTAT")
    for extra in ([6, 7], [8, 7]):
        ask("BEGIN 431")
        for n, k in enumerate([2, 3, 4, 5, 8]):
            add(k, n)
        print(ask("PAIR_END 431"), flush=True)
        if ask("RESUME 431") == "OK RESUME":
            add(extra[0], 5)
            print(ask("PAIR_END 431"), flush=True)
            if ask("RESUME 431") == "OK RESUME":
                add(extra[1], 6)
                print(ask("PAIR_END 431"), flush=True)
        ask("CANCEL")
    for bad in ("-1", "4294967297", "0", "1x"):
        ask("LIVE BEGIN " + bad)
        ask("CANCEL")
    ask("MICSTAT")
    (folder / ("split-" + stage + ".json")).write_text(
        json.dumps(lines, indent=2) + "\n"
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--stage", choices=["before", "after"], required=True)
    args = ap.parse_args()
    with (args.folder / ("split-" + args.stage + ".log")).open("w") as log:
        client = Client(args.port, log)
        try:
            run(client, args.folder, args.stage)
        finally:
            client.s.close()
