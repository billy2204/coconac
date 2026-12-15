"""Verify USB evidence against native C++ and float32 reference fixtures on WSL."""
import json
from pathlib import Path
import shutil

import numpy as np
from evaluate_live_taps import C, F, R, sha
from verify_resume_hil import parse

A = Path("artifacts/live_taps")
app = A/"esp32s3_resume.ino.bin"
observed = json.loads((C/"usb.json").read_text())
expected = json.loads((C/"expected.json").read_text())
assert set(observed["checks"]) == set(expected)
assert "efuse_mac_raw=c878e48fcba4" in observed["info"]
assert f"app_bytes={app.stat().st_size}" in observed["info"]
assert "Hash of data verified." in (C/"flash.log").read_text()
assert sha(app)==sha(Path("/mnt/c/Users/Billy/CoCo-resume/build")/app.name)
for k, row in expected.items():
    actual = parse(observed["checks"][k])
    positions = [int(x) for x in actual["onsets"].split(",") if x]
    assert positions == row["onsets"] and len(positions)==int(actual["count"]), k
    for field in ("passed","clipped","dropout","weak","incomplete","overflow"):
        assert int(actual[field]) == row[field], (k, field)
cmd = observed["commands"]
for i in (2,6,10):
    assert cmd[i][1] == "ERR live_state"
for i in (3,4):
    assert cmd[i][1] == "ERR live_busy"
assert cmd[9][1] == "OK CANCEL"
for i in (5,8):
    m = parse(cmd[i][1])
    assert m["state"]=="insufficient" and m["class"]=="-1" and m["invoke_us"]=="0"
after = parse(cmd[11][1])
assert after["active"]=="1" and int(after["samples"])>int(parse(cmd[0][1])["samples"])
assert after["dma_overflows"]==after["read_errors"]=="0"
fixture = json.loads((C/"windows.json").read_text())
timings = {}
for n, run in zip((5,7),observed["cache_checks"],strict=True):
    assert run[0]=="OK BEGIN" and len(run)==n+2
    end = parse(run[-1])
    scores = np.array([float(x) for x in end["p"].split(",")])
    reference = np.mean([x["score"] for x in fixture[:n]],axis=0)
    err = float(np.max(np.abs(scores-reference)))
    assert err<1e-4 and int(end["taps"])==n
    dsp = sum(int(parse(line)["dsp_us"]) for line in run[1:-1])
    timings[n] = dict(waveadd_dsp_us=dsp, invoke_us=int(end["invoke_us"]),
                      end_us=int(end["total_us"]),compute_us=dsp+int(end["total_us"]),
                      max_score_error=err)
logs = [p for p in C.glob("*.log") if not p.name.startswith(".")]
manifest = dict(app_sha256=sha(app),app_bytes=app.stat().st_size,app_offset="0x10000",
                previous_layout="artifacts/antigravity_resume/esp32",flash_verified=True,
                gate_sha256=sha(F/"tap_gate_weights.h"),precision="float32",
                model_sha256=sha(Path("artifacts/antigravity_resume/model_float32.tflite")),
                hardware="ESP32-S3 rev 0.2 (Mac /dev/cu.usbmodem101)",
                ground_truth_live_accuracy=None)
summary = dict(checks_matched=len(expected),live_background_events=[int(parse(cmd[i][1])["taps"]) for i in (5,8)],
               timing_scope="One run per size on distinct cached development windows. Excludes microphone detection, USB and user waits.",
               timings=timings,negative_paths_passed=True,pytest=(C/"pytest.log").read_text().strip().splitlines()[-1],
               raw_log_sha256={p.name:sha(p) for p in sorted(logs)})
for name in ("usb.json","windows.json","expected.json"):
    shutil.copyfile(C/name,R/name)
for path,obj in [(R/"hardware.json",summary),(A/"manifest.json",manifest)]:
    path.write_text(json.dumps(obj,indent=2)+"\n")
print(summary)
print(manifest)
