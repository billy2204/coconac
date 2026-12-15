import hashlib
import gzip
import json
from pathlib import Path
import subprocess

import pytest
from scripts import build_knowledge as kb
from scripts.restore_chat import restore
from scripts.stories_local import frames
from io import BytesIO


def fixture():
    records = ["Trường được thành lập ngày 1 tháng 2 năm 2001.", "",
               "Ban quản lý tài sản.", "Khoa công nghệ phần mềm.",
               "Nhóm nghiên cứu khoa học.", "### [Chunk 01] Trường\n* Khẩu hiệu: Học và hành.",
               "Hội trường có sức chứa thử nghiệm 111 chỗ."]
    docs = dict(zip(kb.DOCS, records))
    sections = [
        f"## VIH-{i:02d} — Project {i}\nPOC: 0123456789\n### Tóm tắt để trả lời\nMẫu thử số {i}."
        for i in range(1, 25)
    ]
    docs[kb.DOCS[0]] = "# Tài liệu\n" + records[0]
    docs[kb.DOCS[1]] = "\n".join(sections)
    segments = []
    for k, text in docs.items():
        for piece in (sections if k == kb.DOCS[1] else [text]):
            start = text.index(piece)
            segments.append(dict(document_id=k,start=start,end=start+len(piece),text=piece))
    return dict(format="memer-knowledge-export-v1",documents=[dict(id=k,text=v) for k,v in docs.items()],
                segments=segments,entities=[],mentions=[],edges=[])


def test_source_integrity(tmp_path):
    db = fixture()
    manifest = tmp_path / "manifest.json"

    def write():
        raw = json.dumps(db).encode()
        (tmp_path/"knowledge.json.gz").write_bytes(gzip.compress(raw))
        manifest.write_text(json.dumps(dict(format=db["format"],raw_bytes=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),counts={k:len(v) for k,v in db.items()})))

    write()
    assert kb.load(manifest)==db
    (tmp_path/"knowledge.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="digest"):
        kb.load(manifest)
    (tmp_path/"knowledge.json").unlink()
    db["segments"][0]["text"]="unverified"
    write()
    with pytest.raises(ValueError, match="Segment"):
        kb.load(manifest)


def test_embedded_reader(tmp_path):
    data,counts = kb.build(fixture())
    assert sum(counts.values())==30 and b"0123456789" not in data
    index = tmp_path/"data.bin"
    index.write_bytes(data)
    folder=Path("firmware/esp32s3_resume")
    (tmp_path/"knowledge.h").write_bytes((folder/"knowledge.h").read_bytes())
    (tmp_path/"kb_digest.h").write_text(f"constexpr unsigned kbSize={len(data)};")
    restore(tmp_path/"weights.cpp")
    exe=tmp_path/"reader"
    subprocess.run(["g++","-O2","-std=c++17","-ffp-contract=off","-I"+str(tmp_path),
                    "-I"+str(folder),"tests/firmware/kb_test.cpp",str(tmp_path/"weights.cpp"),
                    "-o",str(exe)],check=True)
    qs=["UIT thành lập năm nào?", "thanh lap khi nao", "--","VIH-24",
        "VIH-99","Hội trường VIH có bao nhiêu chỗ?", "Tôi tên là An",
        "Tôi tên gì?", "?Thông tin zzzunknown", "Xin chào"]
    output=subprocess.check_output([str(exe),str(index),*qs],text=True).splitlines()
    assert len(output)==9
    assert all("\tok\tuit-lich-su-thanh-lap" in line and "2001" in line for line in output[:2])
    assert "VIH-24" in output[2] and "Mẫu thử số 24" in output[2]
    assert "111 chỗ" in output[4] and "\tok\tvnu-verified" in output[4]
    assert all("\tok\tmiss" in output[i] and "chưa tìm thấy" in output[i] for i in (3,7))
    assert all(output[i].endswith("\tchat") for i in (5,6,8))


def test_source_frame():
    wire=b"Tquote\nRvnu-hub #4 copy\nD5 600 400 7\n"
    assert b"".join(frames(BytesIO(wire)))==wire
