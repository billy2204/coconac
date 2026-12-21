from pathlib import Path
import subprocess


def test_auto_tap_gate(tmp_path):
    firmware = Path("firmware/esp32s3_resume")
    exe = tmp_path / "auto-tap-test"
    subprocess.run(["g++", "-std=c++17", "-O2", "-I", str(firmware),
                    "tests/firmware/auto_tap_gate_test.cpp", "-o", str(exe)], check=True)
    assert subprocess.check_output([str(exe)], text=True).strip() == "PASS"


def test_auto_session(tmp_path):
    exe = tmp_path / "auto-session-test"
    subprocess.run(["g++", "-std=c++17", "-O2", "-I", "firmware/esp32s3_resume",
                    "tests/firmware/auto_session_test.cpp", "-o", str(exe)], check=True)
    assert subprocess.check_output([str(exe)], text=True).strip() == "PASS"


def test_display_override_caps_confidence(tmp_path):
    exe = tmp_path / "display-override-test"
    subprocess.run(["g++", "-std=c++17", "-O2", "-I", "firmware/esp32s3_resume",
                    "tests/firmware/display_override_test.cpp", "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
