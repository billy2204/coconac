import numpy as np
import pytest

from scripts.retrain_field import balanced, fit, folds, patch, predict


def test_repeats_do_not_multiply_weight():
    g = np.array(["one", "one", "two"])
    np.testing.assert_allclose(balanced(g), [0.5, 0.5, 1.0])


def test_no_shared_recordings_across_folds():
    g = np.array(["CAL-040", "CAL-041", "CAL-042"])
    with pytest.raises(ValueError):
        list(folds(g, [dict(train=["CAL-040"], validation=["CAL-041", "CAL-042"])]))


def test_only_replace_unique_fp32_tensor():
    old, new = np.float32([1.0, 2.0]), np.float32([4.0, 3.0])
    assert patch(b"a" + old.tobytes() + b"b", old, new) == b"a" + new.tobytes() + b"b"
    for raw in (b"absent", old.tobytes() * 2):
        with pytest.raises(ValueError):
            patch(raw, old, new)


def test_fit_respects_groups():
    x = np.array([[1.0, 0.0, 1.0], [0.0, 1.0, 1.0]])
    base = (x.T, np.zeros((3, 3)))
    target = np.eye(3)[:2]

    def train(ix):
        return predict(x, fit(x[ix], base, target[ix], balanced(np.array(["A", "B"])[ix]), 0.01))

    w = train([0, 1])
    np.testing.assert_allclose(w, train([0, 0, 1]), atol=1.0e-6)
    np.testing.assert_equal(w.argmax(1), [0, 1])
