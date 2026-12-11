"""Guard against silently running the portable model through the legacy frontend."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from coco.config import PipelineConfig
from coco.inference_input import prepare_model_input
from coco.portable_frontend import features_from_pcm16


def fixture(tmp_path):
    model = tmp_path / 'candidate.tflite'
    model.write_bytes(b'fixture model identity')
    manifest = {'frontend_id': 'portable-v1',
                'class_names': ['premature', 'mature', 'overmature'],
                'models': {model.name: hashlib.sha256(model.read_bytes()).hexdigest()}}
    (tmp_path / 'model_manifest.json').write_text(json.dumps(manifest))
    pcm = np.zeros(48000, dtype=np.int16)
    pcm[1600:3200] = (12000 * np.exp(-np.arange(1600)/200) *
                      np.sin(np.arange(1600)*.3)).astype(np.int16)
    wav = tmp_path / 'tap.wav'
    sf.write(wav, pcm, 16000, subtype='PCM_16')
    return model, wav, pcm


def test_portable_path_matches_reference_and_checks_model_hash(tmp_path):
    model, wav, pcm = fixture(tmp_path)
    actual = prepare_model_input(wav, model, PipelineConfig())
    expected, _ = features_from_pcm16(pcm)
    np.testing.assert_array_equal(actual[0, ..., 0], expected)
    model.write_bytes(b'wrong model')
    with pytest.raises(ValueError, match='SHA-256'):
        prepare_model_input(wav, model, PipelineConfig())


def test_portable_rejects_wrong_audio_config_and_silence(tmp_path):
    model, wav, pcm = fixture(tmp_path)
    sf.write(wav, pcm, 44100, subtype='PCM_16')
    with pytest.raises(ValueError, match='mono 16 kHz'):
        prepare_model_input(wav, model, PipelineConfig())
    sf.write(wav, np.zeros(48000, np.int16), 16000, subtype='PCM_16')
    with pytest.raises(ValueError, match='No signal'):
        prepare_model_input(wav, model, PipelineConfig())
    cfg = PipelineConfig(); cfg.features.n_mels = 64
    with pytest.raises(ValueError, match='Config differs'):
        prepare_model_input(wav, model, cfg)
