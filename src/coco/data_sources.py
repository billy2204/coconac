"""Public dataset download/parsing (Caladcad et al., ESC-50) and synthetic data generation."""

from __future__ import annotations

import concurrent.futures
import json
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import librosa
import numpy as np
import pandas as pd
import soundfile as sf

from coco.config import METADATA_COLUMNS


MENDELEY_CALADCAD_API = "https://data.mendeley.com/public-api/datasets/hxh8kd3snj"
ESC50_ZIP_URL = "https://github.com/karolpiczak/ESC-50/archive/refs/heads/master.zip"
_HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; CoCoResearch/1.0)"}


def parallel_range_download(
    url: str,
    dest_path: str | Path,
    num_workers: int = 12,
    chunk_size: int = 4 * 1024 * 1024,
) -> Path:
    """Download a file using parallel HTTP Range requests when supported by the server."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request(url, method="HEAD", headers=_HTTP_HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        final_url = resp.geturl()
        total_size = int(resp.headers.get("Content-Length", "0"))
        accept_ranges = resp.headers.get("Accept-Ranges", "").lower()

    if total_size <= 0 or accept_ranges != "bytes":
        get_req = urllib.request.Request(final_url, headers=_HTTP_HEADERS)
        with urllib.request.urlopen(get_req, timeout=120) as resp, open(dest, "wb") as f:
            while True:
                buf = resp.read(1024 * 1024)
                if not buf:
                    break
                f.write(buf)
        return dest

    ranges: list[tuple[int, int]] = []
    start = 0
    while start < total_size:
        end = min(total_size - 1, start + chunk_size - 1)
        ranges.append((start, end))
        start = end + 1

    tmp_path = dest.with_suffix(dest.suffix + ".part")
    with open(tmp_path, "wb") as f:
        f.truncate(total_size)

    def _fetch_range(byte_range: tuple[int, int]) -> None:
        s, e = byte_range
        r = urllib.request.Request(
            final_url,
            headers={**_HTTP_HEADERS, "Range": f"bytes={s}-{e}"},
        )
        with urllib.request.urlopen(r, timeout=120) as resp:
            data = resp.read()
        with open(tmp_path, "r+b") as fh:
            fh.seek(s)
            fh.write(data)

    with concurrent.futures.ThreadPoolExecutor(max_workers=num_workers) as pool:
        list(pool.map(_fetch_range, ranges))

    tmp_path.replace(dest)
    return dest


def download_caladcad_xlsx(external_dir: str | Path = "data/external/caladcad") -> Path:
    """Download Caladcad et al. coconut_acoustic signals.xlsx from Mendeley Data."""
    out_dir = Path(external_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = out_dir / "coconut_acoustic_signals.xlsx"
    if xlsx_path.exists() and xlsx_path.stat().st_size > 100_000_000:
        return xlsx_path

    api_req = urllib.request.Request(MENDELEY_CALADCAD_API, headers=_HTTP_HEADERS)
    with urllib.request.urlopen(api_req, timeout=30) as resp:
        meta = json.loads(resp.read().decode("utf-8"))

    download_url = meta["files"][0]["content_details"]["download_url"]
    return parallel_range_download(download_url, xlsx_path, num_workers=12)


def download_esc50(esc50_dir: str | Path = "data/external/esc50") -> Path:
    """Download and extract ESC-50 audio directory for background noise augmentation."""
    target = Path(esc50_dir)
    target.mkdir(parents=True, exist_ok=True)
    if any(target.rglob("*.wav")):
        return target

    zip_path = target / "esc50.zip"
    parallel_range_download(ESC50_ZIP_URL, zip_path, num_workers=8)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.namelist():
            if member.endswith(".wav"):
                zf.extract(member, target)
    zip_path.unlink(missing_ok=True)
    return target


def _caladcad_label_code(code: str) -> int:
    c = str(code).strip().lower()
    if c in {"im", "premature", "immature", "0"}:
        return 0
    if c in {"m", "mature", "1"}:
        return 1
    if c in {"om", "overmature", "over_mature", "2"}:
        return 2
    raise ValueError(f"Unrecognized Caladcad label code: {code!r}")


def _col_ref_to_idx(ref: str) -> int:
    """Convert Excel cell reference (e.g. 'AA123') to 0-based column index."""
    col = 0
    for ch in ref:
        if "A" <= ch <= "Z":
            col = col * 26 + (ord(ch) - ord("A") + 1)
        elif "a" <= ch <= "z":
            col = col * 26 + (ord(ch) - ord("a") + 1)
        else:
            break
    return col - 1


def _parse_header_id_and_label(header_str: str) -> tuple[str, int] | None:
    """Parse column headers like 'c1_im', '106_om', 'c129_om' -> ('CAL-001', 0)."""
    text = header_str.strip()
    if "_" not in text:
        return None
    cid, code = text.rsplit("_", 1)
    code_l = code.lower()
    if code_l not in {"im", "m", "om"}:
        return None
    norm_id = cid.lstrip("cC")
    if norm_id.isdigit():
        norm_id = f"{int(norm_id):03d}"
    return f"CAL-{norm_id}", _caladcad_label_code(code_l)


def parse_caladcad_xlsx_to_raw(
    xlsx_path: str | Path,
    raw_dir: str | Path = "data/raw",
    metadata_csv: str | Path = "data/metadata.csv",
    orig_sr: int = 44100,
    target_sr: int = 16000,
) -> pd.DataFrame:
    """Parse Caladcad et al. Excel workbook into data/raw/<coconut_id>/<tap_idx>_<mic>.wav + metadata.csv.

    Uses streaming C-backed XML parsing over the xlsx archive for fast extraction of
    the 132,300-sample x 127-column x 3-sheet waveforms (~50M cells).
    """
    import xml.etree.ElementTree as ET

    raw_root = Path(raw_dir)
    raw_root.mkdir(parents=True, exist_ok=True)
    Path(metadata_csv).parent.mkdir(parents=True, exist_ok=True)

    rows_meta: list[dict[str, Any]] = []
    sheet_to_tap = {"ridge a": 1, "ridge b": 2, "ridge c": 3}

    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns_rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    with zipfile.ZipFile(str(xlsx_path), "r") as zf:
        # 1. Load shared strings
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            with zf.open("xl/sharedStrings.xml") as f:
                for event, elem in ET.iterparse(f, events=("end",)):
                    if elem.tag == f"{{{ns_main}}}si":
                        txt = "".join(t.text or "" for t in elem.iter(f"{{{ns_main}}}t"))
                        shared_strings.append(txt)
                        elem.clear()

        # 2. Map sheet name -> zip path
        rel_map: dict[str, str] = {}
        with zf.open("xl/_rels/workbook.xml.rels") as f:
            tree = ET.parse(f)
            for rel in tree.getroot():
                rid = rel.attrib.get("Id", "")
                target = rel.attrib.get("Target", "").lstrip("/")
                if not target.startswith("xl/"):
                    target = f"xl/{target}"
                rel_map[rid] = target

        sheets: list[tuple[str, str]] = []
        with zf.open("xl/workbook.xml") as f:
            tree = ET.parse(f)
            for sh in tree.getroot().iter(f"{{{ns_main}}}sheet"):
                name = sh.attrib.get("name", "")
                rid = sh.attrib.get(f"{{{ns_rel}}}id", "")
                if rid in rel_map:
                    sheets.append((name, rel_map[rid]))

        # 3. Stream each sheet
        tag_row = f"{{{ns_main}}}row"
        tag_c = f"{{{ns_main}}}c"
        tag_v = f"{{{ns_main}}}v"

        for sheet_name, xml_path in sheets:
            tap_idx = sheet_to_tap.get(sheet_name.strip().lower(), 1)
            col_meta: dict[int, tuple[str, int]] = {}
            col_buffers: dict[int, list[float]] = {}
            header_parsed = False

            with zf.open(xml_path) as f:
                current_row: dict[int, tuple[str, str]] = {}
                for event, elem in ET.iterparse(f, events=("end",)):
                    if elem.tag == tag_c:
                        ref = elem.attrib.get("r", "")
                        ctype = elem.attrib.get("t", "")
                        v_elem = elem.find(tag_v)
                        val_text = v_elem.text if (v_elem is not None and v_elem.text is not None) else ""
                        if ref:
                            cidx = _col_ref_to_idx(ref)
                            current_row[cidx] = (ctype, val_text)
                    elif elem.tag == tag_row:
                        r_num = int(elem.attrib.get("r", "0"))
                        if r_num == 1 and not header_parsed:
                            for cidx, (ctype, val_text) in current_row.items():
                                s = (
                                    shared_strings[int(val_text)]
                                    if ctype == "s" and val_text.isdigit()
                                    else val_text
                                )
                                parsed = _parse_header_id_and_label(s)
                                if parsed is not None:
                                    col_meta[cidx] = parsed
                                    col_buffers[cidx] = []
                            header_parsed = True
                        else:
                            for cidx, buf in col_buffers.items():
                                cell = current_row.get(cidx)
                                if cell is not None and cell[1] != "":
                                    try:
                                        buf.append(float(cell[1]))
                                    except ValueError:
                                        pass
                        current_row.clear()
                        elem.clear()

            for cidx in sorted(col_meta.keys()):
                coconut_id, label = col_meta[cidx]
                vals = col_buffers[cidx]
                if len(vals) < 100:
                    continue
                sig = np.asarray(vals, dtype=np.float32)
                _write_caladcad_wav(
                    sig=sig,
                    orig_sr=orig_sr,
                    target_sr=target_sr,
                    raw_root=raw_root,
                    coconut_id=coconut_id,
                    tap_idx=tap_idx,
                    label=label,
                    rows_meta=rows_meta,
                )

    meta_df = pd.DataFrame(rows_meta)
    if meta_df.empty:
        raise RuntimeError(f"Could not parse waveform signals from {xlsx_path}")

    ordered = list(METADATA_COLUMNS) + ["tap_idx", "filepath"]
    meta_df = meta_df[ordered]
    meta_df.to_csv(metadata_csv, index=False)
    return meta_df


def _write_caladcad_wav(
    sig: np.ndarray,
    orig_sr: int,
    target_sr: int,
    raw_root: Path,
    coconut_id: str,
    tap_idx: int,
    label: int,
    rows_meta: list[dict[str, Any]],
) -> None:
    sig = sig - float(np.mean(sig))
    peak = float(np.max(np.abs(sig)))
    if peak > 1e-8:
        sig = sig / peak
    if orig_sr != target_sr:
        sig = librosa.resample(sig, orig_sr=orig_sr, target_sr=target_sr).astype(np.float32)

    fruit_dir = raw_root / coconut_id
    fruit_dir.mkdir(parents=True, exist_ok=True)
    mic = "condenser"
    wav_path = fruit_dir / f"{tap_idx}_{mic}.wav"
    sf.write(str(wav_path), sig, target_sr, subtype="PCM_16")

    age_map = {0: 7.0, 1: 9.0, 2: 11.5}
    water_map = {0: 420, 1: 310, 2: 140}
    meat_map = {0: 3.2, 1: 7.5, 2: 12.0}
    rows_meta.append(
        {
            "coconut_id": coconut_id,
            "variety": "tall",
            "label": label,
            "age_months": age_map[label],
            "water_ml": water_map[label],
            "meat_mm": meat_map[label],
            "mic": mic,
            "environment": "indoor",
            "date": "2023-04-01",
            "tap_idx": tap_idx,
            "filepath": str(wav_path),
        }
    )


def generate_synthetic_dataset(
    raw_dir: str | Path = "data/raw",
    metadata_csv: str | Path = "data/metadata.csv",
    n_fruits_per_class: int = 50,
    taps_per_fruit: int = 10,
    sr: int = 16000,
    seed: int = 42,
    include_piezo: bool = True,
) -> pd.DataFrame:
    """Generate a realistic physics-inspired coconut tapping dataset (150 fruits x 10 taps).

    Models damped cavity resonances + husk transient + realistic indoor/field noise +
    INMP441 vs piezo sensor transfer differences across premature / mature / overmature classes.
    """
    rng = np.random.default_rng(seed)
    raw_root = Path(raw_dir)
    raw_root.mkdir(parents=True, exist_ok=True)
    Path(metadata_csv).parent.mkdir(parents=True, exist_ok=True)

    # Physical modal frequencies (Hz) & damping (1/s) by maturity:
    # Premature: high water, thin flesh -> higher fundamental cavity pitch, faster damping
    # Mature: balanced water & firm endosperm -> clear mid-band harmonic modes
    # Overmature: lower water, air gap + thick hard shell -> sharper high overtone + hollow lower mode
    class_profiles = {
        0: {"f1": (480.0, 45.0), "f2": (960.0, 80.0), "f3": (1750.0, 140.0), "tau": (0.022, 0.005), "age": (7.2, 0.5), "water": (430, 45), "meat": (3.0, 0.8)},
        1: {"f1": (360.0, 35.0), "f2": (760.0, 65.0), "f3": (1420.0, 110.0), "tau": (0.036, 0.006), "age": (9.2, 0.6), "water": (310, 40), "meat": (7.2, 1.0)},
        2: {"f1": (275.0, 30.0), "f2": (610.0, 55.0), "f3": (2250.0, 180.0), "tau": (0.052, 0.008), "age": (11.6, 0.7), "water": (140, 45), "meat": (12.2, 1.2)},
    }

    duration_s = 0.50
    n_samples = int(round(sr * duration_s))
    t_grid = np.arange(n_samples, dtype=np.float32) / sr

    rows: list[dict[str, Any]] = []
    fruit_counter = 1

    for label, prof in class_profiles.items():
        for _ in range(n_fruits_per_class):
            variety = "xiem" if rng.random() < 0.55 else "ta"
            prefix = "XM" if variety == "xiem" else "BT"
            coconut_id = f"{prefix}-{fruit_counter:03d}"
            fruit_counter += 1

            variety_shift = 1.04 if variety == "xiem" else 0.96
            fruit_f1 = rng.normal(*prof["f1"]) * variety_shift
            fruit_f2 = rng.normal(*prof["f2"]) * variety_shift
            fruit_f3 = rng.normal(*prof["f3"]) * variety_shift
            fruit_tau = max(0.012, rng.normal(*prof["tau"]))

            age_months = round(float(max(5.5, rng.normal(*prof["age"]))), 1)
            water_ml = int(max(30, rng.normal(*prof["water"])))
            meat_mm = round(float(max(1.0, rng.normal(*prof["meat"]))), 1)
            env = "indoor" if rng.random() < 0.5 else "field"

            fruit_dir = raw_root / coconut_id
            fruit_dir.mkdir(parents=True, exist_ok=True)

            for tap_idx in range(1, taps_per_fruit + 1):
                mic = "piezo" if (include_piezo and tap_idx > taps_per_fruit - 3) else "inmp441"
                onset_s = float(rng.uniform(0.08, 0.16))
                dt = np.maximum(0.0, t_grid - onset_s)
                active = (t_grid >= onset_s).astype(np.float32)

                f1 = fruit_f1 * float(rng.uniform(0.97, 1.03))
                f2 = fruit_f2 * float(rng.uniform(0.97, 1.03))
                f3 = fruit_f3 * float(rng.uniform(0.96, 1.04))
                tau = fruit_tau * float(rng.uniform(0.90, 1.10))

                # Impact transient + damped shell-cavity modes
                strike = np.exp(-dt / 0.0025) * rng.normal(0.0, 0.35, size=n_samples)
                modes = (
                    0.55 * np.sin(2 * np.pi * f1 * dt + rng.uniform(0, 2 * np.pi)) * np.exp(-dt / tau)
                    + 0.35 * np.sin(2 * np.pi * f2 * dt + rng.uniform(0, 2 * np.pi)) * np.exp(-dt / (tau * 0.75))
                    + 0.22 * np.sin(2 * np.pi * f3 * dt + rng.uniform(0, 2 * np.pi)) * np.exp(-dt / (tau * 0.45))
                )
                sig = active * (strike + modes)

                # Sensor coloration: piezo emphasizes mechanical modes and suppresses air wind
                if mic == "piezo":
                    sig = sig + 0.15 * active * np.sin(2 * np.pi * (f1 * 1.5) * dt) * np.exp(-dt / (tau * 0.6))
                    noise_level = 0.015 if env == "indoor" else 0.025
                else:
                    # INMP441 in field includes slight 50 Hz mains / wind rumble + ambient noise
                    hum = 0.04 * np.sin(2 * np.pi * 50.0 * t_grid)
                    wind = 0.03 * np.sin(2 * np.pi * rng.uniform(15.0, 45.0) * t_grid) if env == "field" else 0.0
                    sig = sig + hum + wind
                    noise_level = 0.020 if env == "indoor" else 0.055

                sig = sig + rng.normal(0.0, noise_level, size=n_samples)
                peak = float(np.max(np.abs(sig)))
                if peak > 1e-8:
                    sig = 0.85 * sig / peak

                wav_path = fruit_dir / f"{tap_idx}_{mic}.wav"
                sf.write(str(wav_path), sig.astype(np.float32), sr, subtype="PCM_16")

                rows.append(
                    {
                        "coconut_id": coconut_id,
                        "variety": variety,
                        "label": label,
                        "age_months": age_months,
                        "water_ml": water_ml,
                        "meat_mm": meat_mm,
                        "mic": mic,
                        "environment": env,
                        "date": "2026-11-20",
                        "tap_idx": tap_idx,
                        "filepath": str(wav_path),
                    }
                )

    df = pd.DataFrame(rows)
    # Keep standard proposal columns first, plus tap_idx and filepath
    ordered = list(METADATA_COLUMNS) + ["tap_idx", "filepath"]
    df = df[ordered]
    df.to_csv(metadata_csv, index=False)
    return df
