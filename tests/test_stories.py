from io import BytesIO
from pathlib import Path
import subprocess

import pytest

from scripts.prepare_stories import export
from scripts.stories_local import frames


def test_lm_frames():
    assert list(frames(BytesIO(b"T cat\nD1 70 68 3\n"))) == [
        b"T cat\n",
        b"D1 70 68 3\n",
    ]
    for wire in (b"", b"T half", b"ERR generate\n", b"T partial\n"):
        with pytest.raises(OSError):
            list(frames(BytesIO(wire)))


def test_lm_weights_tamper(tmp_path):
    (tmp_path / "stories260K.bin").write_bytes(b"bad")
    with pytest.raises(ValueError):
        export(tmp_path, tmp_path / "bad.cpp")


def test_stories_reference(tmp_path):
    cache = Path("../CoCo-training-cache/s3-lm")
    if not all((cache / name).exists() for name in ("stories260K.bin", "tok512.bin")):
        pytest.skip("Use scripts/prepare_stories.py to cache Stories260K first")
    cpp = tmp_path / "stories_weights.cpp"
    export(cache, cpp)
    exe = tmp_path / "stories"
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-O2",
            "-ffp-contract=off",
            "-Ifirmware/esp32s3_resume",
            "tests/firmware/stories_test.cpp",
            str(cpp),
            "-o",
            str(exe),
        ],
        check=True,
    )
    prompts = [
        "Once upon a time",
        "A little cat",
        "One day, Tom",
        "There was a small robot",
        "A blue bird",
    ]
    results = subprocess.check_output(
        [str(exe), *prompts, prompts[0]], text=True
    ).splitlines()
    assert len(results) == 6 and results[-1] == results[0]
    for output, prefix in zip(results, prompts):
        assert output.startswith(prefix) and len(output) > len(prefix)
    assert (
        results[0]
        == "Once upon a time, there was a little girl named Lily. She loved to play outside in the park."
    )
    if (cache / "reference").exists():
        for output, prefix in zip(results, prompts):
            ref = subprocess.check_output(
                [
                    str(cache / "reference"),
                    str(cache / "stories260K.bin"),
                    "-z",
                    str(cache / "tok512.bin"),
                    "-t",
                    "0",
                    "-i",
                    prefix,
                    "-n",
                    "78",
                ],
                text=True,
            )
            assert ref.startswith(output)


def test_coco_vi_inference(tmp_path):
    from scripts.restore_stories_vi import restore

    cpp = tmp_path / "vi_weights.cpp"
    restore(cpp)
    exe = tmp_path / "vi"
    subprocess.run(
        [
            "g++",
            "-std=c++17",
            "-O2",
            "-ffp-contract=off",
            "-Ifirmware/esp32s3_resume",
            "tests/firmware/stories_vi_test.cpp",
            str(cpp),
            "-o",
            str(exe),
        ],
        check=True,
    )
    prompts = [
        "Bạn đang chạy ở đâu?",
        "Xin chào!",
        "Gõ dừa mấy lần?",
        "xin chao",
        "zzzz",
        "Bạn đang chạy ở đâu?",
    ]
    rows = subprocess.check_output([str(exe), *prompts], text=True).splitlines()
    assert len(rows) == len(prompts)
    answers = [row.split("\t", 1)[1] for row in rows]
    assert answers[0] == answers[-1] and "ESP32-S3" in answers[0]
    assert answers[1] == answers[3]
    assert "5 lần" in answers[2] and "chưa biết" in answers[4]
