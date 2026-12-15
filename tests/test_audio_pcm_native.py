"""PCM alignment and retained-buffer regression checks against compiled C++."""
from pathlib import Path
import shutil,subprocess
import pytest

def test_audio_pcm_and_ring_native(tmp_path):
    cc=shutil.which('g++')
    if cc is None:pytest.skip('C++ compiler required for portable audio contracts')
    source=Path(__file__).parent/'firmware/audio_pcm_test.cpp';binary=tmp_path/'audio-test'
    subprocess.run([cc,'-std=c++17','-O2','-ffp-contract=off',str(source),'-o',str(binary)],check=True,capture_output=True,text=True)
    result=subprocess.run([str(binary)],check=True,capture_output=True,text=True)
    assert 'sign/alignment/range and ring wrap/retention/overrun tests passed' in result.stdout
