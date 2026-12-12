import numpy as np
import pytest
from coco.robust_frontend import highband_frames,logmel_window

def test_no_silent_upsampling_for_highband_model():
    with pytest.raises(ValueError,match='>=32kHz'):
        highband_frames(np.ones(16000,np.float32),16000)

def test_no_prediction_input_from_silence_or_nonfinite_data():
    with pytest.raises(ValueError,match='No signal'):
        highband_frames(np.zeros(32000,np.float32),32000)
    x=np.ones(32000,np.float32);x[100]=np.nan
    with pytest.raises(ValueError,match='finite'):
        highband_frames(x,32000)

def test_100ms_contract_and_unsupported_window_rejected():
    x=np.zeros(3200,np.float32);x[320]=1
    y=logmel_window(x)
    assert y.shape==(64,10) and y.dtype==np.float32 and np.isfinite(y).all()
    with pytest.raises(ValueError,match='100ms or200ms'):
        logmel_window(np.zeros(9600,np.float32))
