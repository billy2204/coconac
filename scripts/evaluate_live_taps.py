"""Development-only audit of the on-device tap gate. Reference onsets are algorithmic."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

F = Path("firmware/esp32s3_resume")
R = Path("reports/live_taps")
C = Path("/home/billy/CoCo-training-cache/live-taps")
BACKGROUNDS = [Path("/mnt/c/Users/Billy/CoCo-mic-recordings/20261214-background/capture.s32le"),
               C.parent / "mic-20261215/capture.s32le"]
BRIDGE = r"""
#include "live_taps.h"
#include "tap_gate.h"
#include <cstdio>
static int32_t slots[48000];
static int16_t pcm[48000];
static float filtered[48000], rms[3000], tmp[3000];
static coco_resume::RawWork raw;
static float w[3200], f[800];
static coco_resume::MelWork mel;
int main() {
  unsigned n;
  while (fread(&n,4,1,stdin)==1) {
    if(n<6400 || n>48000 || fread(slots,4,n,stdin)!=n) return 2;
    for (unsigned i=0;i<n;++i) pcm[i]=coco_audio::pcm16(slots[i]);
    unsigned onset[4];
    unsigned old=coco_resume::detect(pcm,n,onset,raw);
    auto d=coco_live::detect(slots,n,filtered,rms,tmp);
    unsigned passed=0;
    for (unsigned i=0;i<d.count;++i) {
      if (!coco_live::feature(filtered,n,d.onset[i],w,f,mel)) return 3;
      if (coco_live::passSpectrum(f)) ++passed;
    }
    printf("%u %u %u %u %u %u %u %u",old,passed,d.clipped,d.dropout,d.weak,d.incomplete,d.overflow,d.count);
    for(unsigned i=0;i<d.count;++i) printf(" %u",d.onset[i]);
    puts("");
  }
}
"""


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit():
    C.mkdir(exist_ok=True, parents=True)
    R.mkdir(exist_ok=True, parents=True)
    manifest = Path("reports/antigravity_resume/development_events.json")
    records = defaultdict(list)
    hashes = {}
    for e in json.loads(manifest.read_text()):
        records[e["source"]].append(e["onset"])
        hashes[e["source"]] = e["source_sha256"]
    assert len(records) == 327
    clips = {}
    for path in sorted(records):
        assert sha(Path(path)) == hashes[path]
        audio, rate = sf.read(path, dtype="int32")
        assert rate == 16000 and audio.ndim == 1 and 6400 <= len(audio) <= 48000
        clips[path] = audio
    for p in BACKGROUNDS:
        raw = np.fromfile(p, "<i4")
        assert raw.shape == (48000,)
        clips[p.parent.name] = raw
        clips[p.parent.name+"-pcm16"] = raw & -65536
    noise_manifest = Path("reports/robust_research/noise_provenance.json")
    stress = {}
    for rec in json.loads(noise_manifest.read_text())["recordings"]:
        if rec["role"] != "stress_only":
            continue
        path = Path(rec["path"])
        assert sha(path) == rec["sha256"]
        x, rate = sf.read(path, dtype="float32")
        # Same first three seconds at the two detectors' common maximum length.
        y = resample_poly(x, 16000, rate)[:48000]
        assert y.shape == (48000,)
        clips[str(path)] = np.rint(np.clip(y*32768,-32768,32767)).astype("<i4") * 65536
        stress[str(path)] = rec["category"]
    assert len(stress) == 64
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp)/"audit"
        subprocess.run(["g++","-std=c++17","-O3","-ffp-contract=off","-I",str(F),
                        str(F/"assets.cpp"),"-x","c++","-","-o",str(exe)],input=BRIDGE.encode(),check=True)
        lines = subprocess.check_output([str(exe)],input=b"".join(struct.pack("<I",len(c))+c.tobytes() for c in clips.values())).splitlines()
    assert len(lines) == len(clips)
    results = {}
    summary = Counter()
    for (path, audio), line in zip(clips.items(),lines):
        old, passed, clipped, dropout, weak, incomplete, overflow, count, *onsets = map(int,line.split())
        assert len(onsets) == count
        results[path] = dict(frames=len(audio), old=old, passed=passed, onsets=onsets, clipped=clipped, dropout=dropout,
                             weak=weak, incomplete=incomplete, overflow=overflow)
        if path in records:
            expected = records[path]
            assert old == len(expected)
            exact = len(set(onsets).intersection(expected))
            summary.update(dict(recordings=1, old_events=old, live_events=count,
                                exact_matching_onsets=exact, retained_recordings=int(count>0),
                                all_onsets_unchanged=int(expected==onsets), clipped=clipped,
                                dropout=dropout, weak=weak, incomplete=incomplete, overflow=overflow))
    gate = json.loads((R/"tap_gate.json").read_text())
    assert gate["header_sha256"] == sha(F/"tap_gate_weights.h")
    for k in [*records,*stress]:
        assert results[k]["passed"] == gate["deploy_counts_for_parity_only"].get(k,0), k
    backgrounds = {k:v for k,v in results.items() if k not in records and k not in stress}
    negatives = {k:dict(category=stress[k],**results[k]) for k in stress}
    stress_summary = dict(after_spectrum=sum(v["passed"] for v in negatives.values()),clips=len(stress),seconds_per_clip=3,old_events=sum(v["old"] for v in negatives.values()),
                          live_events=sum(len(v["onsets"]) for v in negatives.values()),
                          clips_with_events=sum(bool(v["onsets"]) for v in negatives.values()),
                          clips_reaching_five=sum(len(v["onsets"])>=5 for v in negatives.values()),
                          events_by_category={cat:sum(len(v["onsets"]) for v in negatives.values()
                                                     if v["category"]==cat) for cat in sorted(set(stress.values()))})
    print(stress_summary)
    report = dict(scope="Development only. Old onsets are detector outputs, not hand labels. "
                  "PCM16 background conversions are paired checks of the same two captures.",
                  summary=summary, backgrounds=backgrounds, stress_summary=stress_summary, negatives=negatives,
                  hashes={str(p):sha(p) for p in [*BACKGROUNDS, noise_manifest, manifest, F/"tap_gate.h", F/"tap_gate_weights.h", F/"live_taps.h",F/"assets.cpp"]},
                  recordings={k:results[k] for k in records})
    (R/"development.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(dict(summary=summary,backgrounds=backgrounds),indent=2))
    # Transfer only representative PCM16 fixtures for the Mac USB bridge.
    chosen = list(dict.fromkeys([next(k for k,v in results.items() if k in records and len(v['onsets'])==n)
                                for n in sorted({len(results[k]['onsets']) for k in records})]))
    chosen += [next(k for k in stress if stress[k]==cat and results[k]["onsets"])
               for cat in sorted({stress[k] for k in stress if results[k]["onsets"]})]
    chosen += [k for k in backgrounds if k.endswith("-pcm16")]
    with (C/"check.bin").open("wb") as out:
        for k in chosen:
            out.write((clips[k] >> 16).astype("<i2").tobytes())
    (C/"expected.json").write_text(json.dumps({k:results[k] for k in chosen},indent=2))


if __name__ == "__main__":
    audit()
