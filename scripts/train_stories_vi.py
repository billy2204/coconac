"""Train the tiny Vietnamese causal LM on the Windows WSL GPU, export tied FP32 weights.
No fruit data or chat logs. Synthetic phrase drills are for a limited demo only.
"""

from pathlib import Path
import json, random, re, unicodedata
import numpy as np
import tensorflow as tf

C = Path("../CoCo-training-cache/s3-lm")
D, F, L, V = 64, 172, 5, 512
S = 40
tf.keras.utils.set_random_seed(17)
tf.config.experimental.enable_tensor_float_32_execution(False)
for gpu in tf.config.list_physical_devices("GPU"):
    tf.config.experimental.set_memory_growth(gpu, True)
assert tf.config.list_physical_devices("GPU")


def fold(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    return re.findall(
        "[a-z0-9]+|[+]", "".join(c for c in s if not unicodedata.combining(c))
    )


def words(s):
    return re.findall(r"192\.168\.4\.1|0,7|[^ !?,.]+|[!?,.]", s)


pairs = []
for line in Path("scripts/stories_vi.txt").read_text().splitlines():
    if line.startswith("#") or not line:
        continue
    q, a = line.split(" => ")
    pairs.append((q.split("|"), a.split("|")))
prefixes = [
    "",
    "",
    "",
    "coco",
    "bạn ơi",
    "này",
    "cho tôi hỏi",
    "mình hỏi",
    "xin hỏi",
    "hãy",
]
suffixes = ["", "", "", "vậy", "nhé", "ạ", "đi", "nào", "thế", "bạn ơi", "coco"]
source = sorted(
    {w for p, _ in pairs for q in p for w in fold(q)}
    | set(fold(" ".join(prefixes + suffixes)))
)
target = sorted({w for _, a in pairs for text in a for w in words(text)})
# 0 pad, 1 start, 2 end, 3 answer boundary, 4 unknown.
ins = {w: 5 + i for i, w in enumerate(source)}
offset = 5 + len(ins)
outs = {w: i + offset for i, w in enumerate(target)}
assert offset + len(outs) <= V


def encode(q):
    ids = [ins.get(w, 4) for w in fold(q)] if q != "<unk>" else [4]
    if not ids or ids.count(4) * 2 > len(ids):
        ids = [4]
    return [1] + ids + [3]


def row(q, a):
    start = encode(q)
    values = start + [outs[w] for w in words(a)] + [2]
    assert len(values) <= S + 1
    return values + [0] * (S + 1 - len(values)), len(start) - 1


cases = []
for qs, answers in pairs:
    for _ in range(112):
        q = random.choice(qs)
        if q != "<unk>":
            q = " ".join([random.choice(prefixes), q, random.choice(suffixes)])
        cases.append(row(q, random.choice(answers)))
    for q in qs:
        cases.extend([row(q, answers[0])] * 4)
tokens, starts = map(lambda a: tf.constant(a, tf.int32), zip(*cases))
print("vocab", len(ins), len(outs), "training sequences", len(cases), flush=True)


def rand(*dims):
    return tf.Variable(tf.random.normal(dims, stddev=0.06))


def ones(*dims):
    return tf.Variable(tf.ones(dims))


emb = rand(V, D)
rn = ones(L, D)
wq = rand(L, D, D)
wk = rand(L, 32, D)
wv = rand(L, 32, D)
wo = rand(L, D, D)
fn = ones(L, D)
w1 = rand(L, F, D)
w2 = rand(L, D, F)
w3 = rand(L, F, D)
last = ones(D)
params = [emb, rn, wq, wk, wv, wo, fn, w1, w2, w3, last]
angle = tf.range(S, dtype=tf.float32)[None, :, None, None] * tf.constant(
    [1.0, 0.1, 0.01, 0.001]
)
cs, sn = tf.cos(angle), tf.sin(angle)
mask = (1 - tf.linalg.band_part(tf.ones((S, S)), -1, 0)) * (-1e8)


def norm(x, scale):
    return x * tf.math.rsqrt(tf.reduce_mean(x * x, -1, keepdims=True) + 1e-5) * scale


def mul(x, w):
    return tf.matmul(x, w, transpose_b=True)


def rotate(x, h):
    a, b = tf.unstack(tf.reshape(x, [-1, S, h, 4, 2]), axis=-1)
    return tf.reshape(tf.stack([a * cs - b * sn, a * sn + b * cs], -1), [-1, S, h, 8])


def model(ids):
    x = tf.gather(emb, ids)
    for l in range(L):
        z = norm(x, rn[l])
        q = rotate(mul(z, wq[l]), 8)
        k = tf.repeat(rotate(mul(z, wk[l]), 4), 2, axis=2)
        v = tf.repeat(tf.reshape(mul(z, wv[l]), [-1, S, 4, 8]), 2, axis=2)
        score = tf.einsum("bthd,bshd->bhts", q, k) * (8**-0.5)
        att = tf.nn.softmax(score + mask)
        h = tf.reshape(tf.einsum("bhts,bshd->bthd", att, v), [-1, S, D])
        x = x + mul(h, wo[l])
        z = norm(x, fn[l])
        x = x + mul(tf.nn.silu(mul(z, w1[l])) * mul(z, w3[l]), w2[l])
    return mul(norm(x, last), emb)


opt = tf.keras.optimizers.Adam(learning_rate=0.003, global_clipnorm=1.0)
opt.build(params)


@tf.function(jit_compile=True)
def train(idx):
    ids = tf.gather(tokens, idx)
    truth = ids[:, 1:]
    valid = tf.cast(
        (truth > 0) & (tf.range(S)[None, :] >= tf.gather(starts, idx)[:, None]),
        tf.float32,
    )
    with tf.GradientTape() as tape:
        z = model(ids[:, :S])
        loss = tf.nn.sparse_softmax_cross_entropy_with_logits(labels=truth, logits=z)
        loss = tf.reduce_sum(loss * valid) / tf.reduce_sum(valid)
    grads = tape.gradient(loss, params)
    opt.apply_gradients(zip(grads, params))
    return loss


def export():
    w = np.concatenate([t.numpy().reshape(-1) for t in params])
    assert len(w) == 260032 and np.isfinite(w).all()
    w.astype("<f4").tofile(C / "vi.bin")
    (C / "vi.json").write_text(
        json.dumps(dict(source=source, target=target), ensure_ascii=False)
    )
    with (C / "vi_weights.cpp").open("w") as out:
        out.write("namespace tiny {\nalignas(16) extern const float viWeights[] = {\n")
        for i in range(0, len(w), 8):
            out.write(",".join(float(v).hex() + "f" for v in w[i : i + 8]) + ",\n")
        out.write("};\nextern const char *const viWords[512]={\n")
        out.write(
            ",\n".join(
                json.dumps(t, ensure_ascii=False) for t in [""] * 5 + source + target
            )
        )
        out.write(
            "};\nextern const int viStart="
            + str(offset)
            + ", viEnd="
            + str(offset + len(target))
            + ";\n}\n"
        )


for i in range(1450):
    if i == 950:
        opt.learning_rate.assign(0.0007)
    loss = train(tf.constant(np.random.randint(0, len(cases), 64, dtype=np.int32)))
    if i % 100 == 0:
        print(i, float(loss), flush=True)
print("loss", float(loss), flush=True)
export()
