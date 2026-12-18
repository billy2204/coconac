"""Adapt frozen CoCo FP32 encoders to hand taps. Verify original weights before changing the dense layers."""

import hashlib
import re
import subprocess
import zlib
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import log_softmax, softmax

BASE_COMMIT = "8951221624287fc247ca359633aebbabefd6098d"
FILES = [("assets.cpp", "kModelBlob"), ("legacy_weights.h", "kPacked")]
ORIGINAL = [
    "24655c7e088bb3d4a420255a1b98ae7324bacd4315918c9a95ba896fdaf1ae31",
    "9e56754eea43dbd8fda9bfd07b76511cd62f776c9830e90b22f8974e574b1e9f",
]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def original(i, base_dir=None):
    name, symbol = FILES[i]
    try:
        text = (
            (base_dir / name).read_text()
            if base_dir
            else subprocess.check_output(
                ["git", "show", f"{BASE_COMMIT}:firmware/esp32s3_resume/{name}"],
                cwd=Path(__file__).resolve().parent,
                text=True,
                stderr=subprocess.PIPE,
            )
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            "Fetch the base models with git fetch origin feature/s3-ble-audio-20261217"
        ) from exc
    data = text.split(symbol + "[")[1].split("{")[1].split("}")[0]
    raw = zlib.decompress(bytes(map(int, re.findall(r"\d+", data))))
    if digest(raw) != ORIGINAL[i]:
        raise ValueError(name)
    return raw


def balanced(groups):
    _, ix, counts = np.unique(groups, return_inverse=True, return_counts=True)
    return 1.0 / counts[ix]


def folds(groups, spec):
    for split in spec:
        a, b = [np.isin(groups, split[k]) for k in ("train", "validation")]
        twins = np.isin(groups, ["CAL-040", "CAL-041"])
        if not np.all(a ^ b) or (any(a & twins) and any(b & twins)):
            raise ValueError("Inconsistent fruit split or shared recordings")
        yield a, b


def patch(raw, old, new):
    before = old.astype("<f4").tobytes()
    if old.shape != new.shape or raw.count(before) != 1 or not np.isfinite(new).all():
        raise ValueError("Unexpected FP32 tensor")
    return raw.replace(before, new.astype("<f4").tobytes(), 1)


def fit(x, base, target, weights, penalty=1.0):
    """Distill both dense layers with an L2 penalty on the change in parameters."""
    w, v = base

    def split(d):
        return w + d[: w.size].reshape(w.shape), v + d[w.size :].reshape(v.shape)

    def loss(delta):
        u, q = split(delta)
        a = x @ u
        h = np.maximum(a, 0.0)
        lp = log_softmax(h @ q[:-1] + q[-1], axis=1)
        error = (np.exp(lp) - target) * weights[:, None]
        grad = x.T @ ((error @ q[:-1].T) * (a > 0))
        gradient = np.r_[grad.ravel(), (h.T @ error).ravel(), error.sum(0)]
        value = -weights @ (target * lp).sum(1) + 0.5 * penalty * (delta @ delta)
        return value, gradient + penalty * delta

    result = minimize(
        loss,
        np.zeros(w.size + v.size),
        method="L-BFGS-B",
        jac=True,
        options=dict(maxiter=5000, ftol=1e-9),
    )
    if not result.success or not np.isfinite(result.fun):
        raise RuntimeError(result.message)
    return split(result.x)


def predict(x, params):
    w, v = params
    return softmax(np.maximum(x @ w, 0.0) @ v[:-1] + v[-1], axis=1)


def features(raw, fs):
    import tensorflow as tf

    model = tf.lite.Interpreter(
        model_content=raw,
        num_threads=1,
        experimental_preserve_all_tensors=True,
        experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES,
    )
    model.allocate_tensors()
    hidden, fc, out = model._get_ops_details()[-3:]
    if (
        hidden["op_name"] != "FULLY_CONNECTED"
        or fc["op_name"] != "FULLY_CONNECTED"
        or out["op_name"] != "SOFTMAX"
    ):
        raise ValueError("Unsupported model")
    h = hidden["inputs"][0]
    weights = []
    for op in (hidden, fc):
        _, w, b = op["inputs"]
        weights.append(np.vstack((model.get_tensor(w).T, model.get_tensor(b))).astype(float))
    x, p = [], []
    for spec in fs:
        model.set_tensor(model.get_input_details()[0]["index"], spec[None, :, :, None])
        model.invoke()
        x.append(model.get_tensor(h)[0])
        p.append(model.get_tensor(out["outputs"][0])[0])
    x = np.column_stack((x, np.ones(len(x))))
    np.testing.assert_allclose(predict(x, weights), p, atol=5e-6)
    return x, weights, np.array(p)


def metrics(g, y, probs):
    counts = np.zeros((3, 3), int)
    for group in np.unique(g):
        take = g == group
        (label,) = np.unique(y[take])
        counts[label, probs[take].mean(0).argmax()] += 1
    return dict(taps=int((probs.argmax(1) == y).sum()), fruit_confusion=counts.tolist())
