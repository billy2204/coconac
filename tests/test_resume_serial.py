"""Regression tests for binary USB framing and strict numerical label parity."""
from pathlib import Path
import importlib.util,io,struct,zlib
import pytest
spec=importlib.util.spec_from_file_location('resume_hil',Path(__file__).parents[1]/'scripts/verify_resume_hil.py');hil=importlib.util.module_from_spec(spec);spec.loader.exec_module(hil)
def client(payload,crc=None):
    c=hil.Client.__new__(hil.Client);crc=zlib.crc32(payload) if crc is None else crc
    c.s=io.BytesIO(f'FEATURE id=4 event=2 crc={crc:08x} bytes=3200\r\n'.encode()+payload+b'\n');c.log=io.StringIO();return c

def test_binary_feature_payload_preserves_embedded_linebreaks():
    values=[struct.unpack('<f',b'\n\r\n\r')[0]]+[float(i)/800 for i in range(799)]
    payload=struct.pack('<800f',*values);assert client(payload).feature()==struct.unpack('<800f',payload)

def test_corrupt_feature_crc_rejected():
    with pytest.raises(AssertionError):client(bytes(3200),0).feature()

def test_truncated_feature_payload_rejected():
    with pytest.raises(AssertionError):client(bytes(100)).feature()

def test_small_score_error_must_not_hide_label_flip():
    # The score delta is below1e-4, but the winning class still changes.
    with pytest.raises(AssertionError):hil.score_error('RESULT p=0.50001,0.49999,0',[.49999,.50001,0])

def test_nonfinite_score_rejected():
    with pytest.raises(AssertionError):hil.score_error('RESULT p=nan,0.5,0.5',[0,.5,.5])

def test_payload_waits_for_cumulative_ack_each_block():
    class Link:
        def __init__(self):self.blocks=[];self.received=0
        def write(self,b):self.blocks.append(bytes(b));self.received+=len(b);return len(b)
        def readline(self):return f'ACK {self.received}\n'.encode()
    c=hil.Client.__new__(hil.Client);c.s=Link();c.log=io.StringIO();data=bytes(range(256))*5;c.write_payload(data)
    assert list(map(len,c.s.blocks))==[512,512,256] and b''.join(c.s.blocks)==data

def test_payload_wrong_ack_aborts_before_next_block():
    class Link:
        writes=0
        def write(self,b):self.writes+=1;return len(b)
        def readline(self):return b'ACK 0\n'
    c=hil.Client.__new__(hil.Client);c.s=Link();c.log=io.StringIO()
    with pytest.raises(AssertionError):c.write_payload(bytes(1024))
    assert c.s.writes==1
