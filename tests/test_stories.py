from io import BytesIO
import subprocess
import pytest
from scripts.stories_local import frames
from scripts.restore_chat import restore


def test_lm_frames():
    expected = [b"P1\n", b"T chao\n", b"D1 70 68 3\n"]
    assert list(frames(BytesIO(b"".join(expected)))) == expected
    for wire in (b"", b"T half", b"ERR generate\n", b"T partial\n"):
        with pytest.raises(OSError):
            list(frames(BytesIO(wire)))


@pytest.fixture(scope="module")
def ask(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("chat")
    cpp = tmp / "chat_weights.cpp"
    restore(cpp)
    exe = tmp / "test-chat"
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

    def run(*args):
        lines = subprocess.check_output([str(exe), *args], text=True).splitlines()
        return [s.split("\t", 1)[1] for s in lines]

    return run


def test_conversation_context(ask):
    r = ask(
        "Tôi tên là An",
        "Tôi tên gì?",
        "--",
        "Tôi tên là Minh",
        "Tôi tên gì?",
        "--",
        "Tôi tên gì?",
    )
    assert r[1] == "Bạn tên là An." and r[3] == "Bạn tên là Minh."
    assert "chưa biết" in r[4]


def test_follow_up(ask):
    r = ask(
        "bạn biết gì về đại học quốc gia HCM",
        "thành lập khi nào?",
        "--",
        "Gõ dừa mấy lần?",
        "cách nhau bao lâu",
    )
    assert "1995" in r[0] and "27 tháng 1 năm 1995" in r[1]
    assert "5 lần" in r[2] and "0,7 giây" in r[3]


def test_bad_input(ask):
    r = ask("a" * 32, "xin " * 18 + "xin", "Xin chào")
    assert r[:2] == ["[error -1]", "[error -1]"]
    assert "CoCo" in r[2]


def test_prefix_cache_and_window_shift(ask):
    questions = ["Tôi tên là An", "Tôi tên gì?", "Mình tên là Minh", "Tôi tên gì?"]
    warm = ask(*questions)
    cold = ask(*[arg for question in questions for arg in ("--cold", question)])
    assert warm == cold
    assert warm[1] == "Bạn tên là An." and warm[3] == "Bạn tên là Minh."
