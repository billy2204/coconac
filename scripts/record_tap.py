"""Interactive CLI helper to record coconut tap samples and append to data/raw + metadata.csv."""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

import pandas as pd
import sounddevice as sd
import soundfile as sf


def main() -> None:
    parser = argparse.ArgumentParser(description="Record coconut tap WAV sample (16 kHz mono 16-bit).")
    parser.add_argument("--coconut-id", required=True, help="Fruit ID, e.g. BT-023")
    parser.add_argument("--tap-idx", type=int, required=True, help="Tap index, e.g. 1..10")
    parser.add_argument("--label", type=int, required=True, choices=[0, 1, 2], help="0=premature, 1=mature, 2=overmature")
    parser.add_argument("--variety", default="xiem", help="xiem or ta")
    parser.add_argument("--age-months", type=float, default=8.5)
    parser.add_argument("--water-ml", type=int, default=320)
    parser.add_argument("--meat-mm", type=float, default=6.5)
    parser.add_argument("--mic", default="inmp441", choices=["inmp441", "piezo", "usb"])
    parser.add_argument("--environment", default="indoor", choices=["indoor", "field"])
    parser.add_argument("--duration", type=float, default=0.6, help="Recording duration in seconds")
    parser.add_argument("--sr", type=int, default=16000)
    parser.add_argument("--raw-dir", default="data/raw")
    parser.add_argument("--metadata", default="data/metadata.csv")
    args = parser.parse_args()

    out_dir = Path(args.raw_dir) / args.coconut_id
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = out_dir / f"{args.tap_idx}_{args.mic}.wav"

    print(f"Recording {args.duration}s at {args.sr} Hz... tap coconut now!")
    audio = sd.rec(int(args.duration * args.sr), samplerate=args.sr, channels=1, dtype="float32")
    sd.wait()
    sf.write(str(wav_path), audio[:, 0], args.sr, subtype="PCM_16")
    print(f"Saved {wav_path}")

    row = {
        "coconut_id": args.coconut_id,
        "variety": args.variety,
        "label": args.label,
        "age_months": args.age_months,
        "water_ml": args.water_ml,
        "meat_mm": args.meat_mm,
        "mic": args.mic,
        "environment": args.environment,
        "date": dt.date.today().isoformat(),
        "tap_idx": args.tap_idx,
        "filepath": str(wav_path),
    }

    meta_path = Path(args.metadata)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    if meta_path.exists():
        df = pd.read_csv(meta_path)
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    else:
        df = pd.DataFrame([row])
    df.to_csv(meta_path, index=False)
    print(f"Updated {meta_path}")


if __name__ == "__main__":
    main()
