from pathlib import Path
import subprocess


def test_live_firmware_session(tmp_path):
    firmware = Path("firmware/esp32s3_resume")
    exe = tmp_path/"test-live"
    subprocess.run(["g++", "-std=c++17", "-O2", "-ffp-contract=off", "-I", str(firmware),
                    "tests/firmware/live_session_test.cpp", str(firmware/"assets.cpp"),
                    "-o", str(exe)], check=True)
    assert subprocess.check_output([str(exe)], text=True).strip() == "PASS"
