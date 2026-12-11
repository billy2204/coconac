"""Tests for missed impacts and unequal ridge counts in the new research path."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from prepare_robust_audio import event_offsets,feature
from research_robust_models import fruit_probs

def test_detector_retains_two_distinct_impacts():
    x=np.zeros(16000,np.float32)
    t=np.arange(1600)/16000
    pulse=(np.sin(2*np.pi*5000*t)*np.exp(-t/.012)).astype(np.float32)
    x[1600:3200]+=pulse;x[9600:11200]+=.7*pulse
    offsets=event_offsets(x)
    assert any(abs(p-1600)<320 for p in offsets)
    assert any(abs(p-9600)<320 for p in offsets)

def test_ridge_balance_prevents_many_events_overruling_other_ridges():
    f=np.array(['a']*7);r=np.array(['A']*5+['B','C'])
    p=np.array([[.9,.05,.05]]*5+[[.05,.9,.05]]*2)
    ids,out=fruit_probs(f,r,p)
    assert ids.tolist()==['a']
    assert out.argmax(1).tolist()==[1]

def test_32k_features_retain_high_frequency_response():
    t=np.arange(6400)/32000
    x=(np.sin(2*np.pi*11000*t)*np.exp(-t/.04)).astype(np.float32)
    m=feature(x,32000)
    assert m.shape==(64,20) and np.isfinite(m).all()
    assert int(m.mean(1).argmax())>40
