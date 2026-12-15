"""Train the tiny Vietnamese causal LM on the Windows WSL GPU, export tied FP32 weights.
No fruit data or chat logs. Synthetic phrase drills are for a limited demo only.
"""

from pathlib import Path
import json, random, re, unicodedata, argparse
import numpy as np
import tensorflow as tf

parser = argparse.ArgumentParser()
parser.add_argument("--reader", action="store_true", help="Learn the evidence-copy and no-match turns")
reader = parser.parse_args().reader
C = Path("../CoCo-training-cache") / ("kb-20261215" if reader else "s3-lm15")
C.mkdir(parents=True, exist_ok=True)
D, F, L, V = 128, 352, 6, 1280
S = 64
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
    return re.findall(r"192\.168\.4\.1|[0-9]+,[0-9]+|[^ !?,.]+|[!?,.]", s)


pairs = []
for line in Path("scripts/chat_vi.txt").read_text().splitlines():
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
rng = random.Random(2026)
turns = []


def pair(q, a):
    return (q, a)


def add_turns(q, a, follow, reply, n):
    for _ in range(n):
        turns.append(
            [
                (rng.choice(q.split("|")), rng.choice(a.split("|"))),
                (rng.choice(follow.split("|")), rng.choice(reply.split("|"))),
            ]
        )


for name in "An Bình Cường Duy Đạt Đức Giang Hà Hải Hạnh Hùng Hương Khoa Khánh Linh Long Minh My Nam Ngọc Phúc Quang Sơn Thảo Trang Tú Tuấn Vy Vân Billy Lan Hoa Mai Phương Hiếu Thanh Tâm Quân Anh Bảo Huy Trí Thịnh Hân Trâm".split():
    add_turns(
        f"mình tên {name}|tôi tên là {name}|tôi là {name}|tên tôi là {name}|chào bạn mình tên {name}|tôi tên {name}|gọi tôi là {name}",
        f"Chào {name}! Rất vui được gặp bạn.",
        "tên tôi là gì|tôi tên gì|bạn nhớ tên tôi không|bạn còn nhớ tên mình không|tôi là ai|tên mình là gì|bạn nhớ tôi tên gì không|tôi tên là gì",
        f"Bạn tên là {name}.",
        40,
    )
for color in [
    "đỏ",
    "cam",
    "vàng",
    "xanh",
    "xanh lá",
    "xanh dương",
    "tím",
    "hồng",
    "đen",
    "trắng",
]:
    add_turns(
        f"mình thích màu {color}|màu yêu thích của tôi là {color}|tôi thích màu {color}|tôi rất thích màu {color}",
        f"Màu {color} đẹp đấy!",
        "tôi thích màu gì|màu yêu thích của tôi là gì|bạn nhớ tôi thích màu nào không|mình thích màu nào|tôi thích gì",
        f"Bạn thích màu {color}.",
        70,
    )
for fruit in [
    "dừa",
    "xoài",
    "cam",
    "táo",
    "ổi",
    "chuối",
    "lê",
    "bưởi",
    "nho",
    "dưa hấu",
    "sầu riêng",
]:
    add_turns(
        f"mình thích ăn {fruit}|tôi thích quả {fruit}|tôi thích ăn {fruit}|tôi thích {fruit}|tôi rất thích trái {fruit}",
        f"Bạn thích {fruit} à?",
        "tôi thích ăn gì|tôi thích quả gì|mình thích trái gì|tôi thích trái cây nào|tôi thích gì",
        f"Bạn thích ăn {fruit}.",
        55,
    )
for place in [
    "Hà Nội",
    "Đà Nẵng",
    "Sài Gòn",
    "Huế",
    "Cần Thơ",
    "Đà Lạt",
    "Hải Phòng",
    "Nha Trang",
]:
    add_turns(
        f"mình sống ở {place}|tôi đang sống ở {place}|nhà tôi ở {place}|tôi ở {place}",
        f"Bạn sống ở {place} à?",
        "tôi sống ở đâu|nhà tôi ở đâu|mình ở đâu|tôi ở đâu",
        f"Bạn sống ở {place}.",
        60,
    )


def find(keyword):
    return next((q, a) for q, a in pairs if keyword in q)


def followup(keyword, follow, answer):
    qs, aa = find(keyword)
    add_turns("|".join(qs), "|".join(aa), follow, answer, 185)


followup(
    "đhqg tphcm",
    "thành lập năm nào|năm nào|thành lập khi nào|thành lập ngày nào|trường đó thành lập khi nào|nó thành lập năm bao nhiêu|cụ thể ngày nào|ngày nào|lúc nào",
    "ĐHQG-HCM được thành lập ngày 27 tháng 1 năm 1995.",
)
followup(
    "đhqg tphcm",
    "nói thêm đi|làm gì|nhiệm vụ là gì|còn gì nữa|kể thêm|cụ thể hơn|đào tạo gì",
    "ĐHQG-HCM đào tạo đại học, sau đại học và nghiên cứu khoa học trên nhiều lĩnh vực.",
)
followup(
    "đhqg tphcm",
    "học phí bao nhiêu|điểm chuẩn|tuyển sinh thế nào|học phí|điểm chuẩn bao nhiêu",
    "Bạn nên xem thông báo tuyển sinh mới nhất của từng trường.",
)
followup(
    "gõ mấy lần",
    "cách nhau bao lâu|cách nhau mấy giây|nhanh hay chậm|bao lâu",
    "Mỗi lần gõ nên cách nhau khoảng 0,7 giây.",
)
followup(
    "gõ mấy lần",
    "tại sao vậy|sao phải gõ thêm|khi nào|vì sao|gõ thêm mấy lần",
    "Nếu chưa đồng thuận, hãy gõ thêm 2 lần trên cùng trái.",
)
followup(
    "bạn là ai",
    "ở đâu|chạy ở đâu|trên chip nào|cụ thể hơn",
    "Mình chạy ngay trên chip ESP32-S3.",
)
followup(
    "bạn là ai",
    "bạn làm được gì|còn gì nữa|nói thêm đi|kể thêm",
    "Mình có thể trò chuyện ngắn và hướng dẫn bạn gõ dừa.",
)
followup(
    "bạn khỏe không",
    "tôi cũng khỏe|mình cũng vậy|tôi cũng vậy",
    "Mình rất vui khi nghe vậy!",
)
followup("mình buồn", "có|ừ|muốn|có chứ", "Bạn cứ kể nhé, mình đang lắng nghe.")
followup(
    "mình buồn", "không|thôi|để sau", "Không sao. Khi nào muốn kể, bạn cứ nhắn mình."
)
for q, a in pairs:
    for _ in range(95):
        m = rng.choice(q)
        if m != "<unk>":
            m = " ".join([rng.choice(prefixes), m, rng.choice(suffixes)]).strip()
        turns.append([(m, rng.choice(a))])
    for m in q:
        turns.extend([[(m, a[0])]] * 3)
singles = [t[0] for t in turns if len(t) == 1]
for _ in range(3400):
    prev = rng.choice(turns)[0]
    new = rng.choice(singles)
    if prev[0] not in ("<unk>",) and new[0] not in (
        "tôi tên gì",
        "tôi là ai",
        "tôi sống ở đâu",
        "tôi thích ăn gì",
        "tôi thích màu gì",
    ):
        turns.append([prev, new])
if reader:
    # Teach a copy action on synthetic contexts. No device documents or PII
    # are needed to train this mode. Only the device can expand the action.
    vocab = sorted({w for t in turns for q, _ in t for w in fold(q)})
    vocab += "uit vih trien lam ngay lap truong thanh giam doc tru so doi moi sang tao cong nghe tin robot".split()
    for i in range(5000):
        question = rng.choices(vocab, k=rng.randint(1, 10))
        if i % 4:
            passage = rng.choices(vocab + question, k=rng.randint(2, 10))
            task = ["kbask", *question, "kbpass", *passage, "kbhit"]
            answer = "Theo tài liệu mình tìm được, <cite>"
        else:
            task = ["kbask", *question, "kbmiss"]
            answer = "Mình chưa tìm thấy thông tin này trong tài liệu."
        turns.append([(" ".join(task), answer)])
source = sorted({w for t in turns for q, _ in t for w in fold(q)})
target = sorted({w for t in turns for _, a in t for w in words(a)})
ins = {w: 5 + i for i, w in enumerate(source)}
offset = 5 + len(ins)
outs = {w: i + offset for i, w in enumerate(target)}
print("VOCAB", len(source), len(target), offset + len(outs), flush=True)
assert offset + len(outs) <= V


def encode(q):
    ids = [ins.get(w, 4) for w in fold(q)] if q != "<unk>" else [4]
    if not ids or ids.count(4) * 2 > len(ids):
        ids = [4]
    return [1] + ids + [3]


def row(dialog):
    values = []
    mask = []
    for q, a in dialog:
        ids = encode(q)
        ans = [outs[w] for w in words(a)] + [2]
        values += ids + ans
        mask += [0] * len(ids) + [1] * len(ans)
    return values, mask


cases = []
for t in turns:
    values, mask = row(t)
    if len(values) <= S + 1:
        cases.append(
            (values + [0] * (S + 1 - len(values)), mask + [0] * (S + 1 - len(values)))
        )
tokens, starts = map(lambda a: tf.constant(a, tf.int32), zip(*cases))
print("sequences", len(cases), flush=True)


def rand(*dims):
    return tf.Variable(tf.random.normal(dims, stddev=0.035))


def ones(*dims):
    return tf.Variable(tf.ones(dims))


emb = rand(V, D)
rn = ones(L, D)
wq = rand(L, D, D)
wk = rand(L, 64, D)
wv = rand(L, 64, D)
wo = rand(L, D, D)
fn = ones(L, D)
w1 = rand(L, F, D)
w2 = rand(L, D, F)
w3 = rand(L, F, D)
last = ones(D)
params = [emb, rn, wq, wk, wv, wo, fn, w1, w2, w3, last]
angle = tf.range(S, dtype=tf.float32)[None, :, None, None] * tf.constant(
    [10000.0 ** (-i / 8) for i in range(8)]
)
cs, sn = tf.cos(angle), tf.sin(angle)
mask = (1 - tf.linalg.band_part(tf.ones((S, S)), -1, 0)) * (-1e8)


def norm(x, scale):
    return x * tf.math.rsqrt(tf.reduce_mean(x * x, -1, keepdims=True) + 1e-5) * scale


def mul(x, w):
    return tf.matmul(x, w, transpose_b=True)


def rotate(x, h):
    a, b = tf.unstack(tf.reshape(x, [-1, S, h, 8, 2]), axis=-1)
    return tf.reshape(tf.stack([a * cs - b * sn, a * sn + b * cs], -1), [-1, S, h, 16])


def model(ids):
    x = tf.gather(emb, ids)
    for l in range(L):
        z = norm(x, rn[l])
        q = rotate(mul(z, wq[l]), 8)
        k = tf.repeat(rotate(mul(z, wk[l]), 4), 2, axis=2)
        v = tf.repeat(tf.reshape(mul(z, wv[l]), [-1, S, 4, 16]), 2, axis=2)
        score = tf.einsum("bthd,bshd->bhts", q, k) * (16**-0.5)
        att = tf.nn.softmax(score + mask)
        h = tf.reshape(tf.einsum("bhts,bshd->bthd", att, v), [-1, S, D])
        x = x + mul(h, wo[l])
        z = norm(x, fn[l])
        x = x + mul(tf.nn.silu(mul(z, w1[l])) * mul(z, w3[l]), w2[l])
    return mul(norm(x, last), emb)


opt = tf.keras.optimizers.Adam(learning_rate=0.0015, global_clipnorm=1.0)
opt.build(params)


@tf.function(jit_compile=True)
def train(idx):
    ids = tf.gather(tokens, idx)
    truth = ids[:, 1:]
    valid = tf.cast(tf.gather(starts, idx)[:, 1:], tf.float32)
    with tf.GradientTape() as tape:
        z = model(ids[:, :S])
        loss = tf.nn.sparse_softmax_cross_entropy_with_logits(labels=truth, logits=z)
        loss = tf.reduce_sum(loss * valid) / tf.reduce_sum(valid)
    grads = tape.gradient(loss, params)
    opt.apply_gradients(zip(grads, params))
    return loss


def export():
    w = np.concatenate([t.numpy().reshape(-1) for t in params])
    assert len(w) == 1271424 and np.isfinite(w).all()
    w.astype("<f4").tofile(C / "vi.bin")
    (C / "vi.json").write_text(
        json.dumps(dict(source=source, target=target), ensure_ascii=False)
    )


for i in range(2500 if reader else 2100):
    if i == (1800 if reader else 1450):
        opt.learning_rate.assign(0.00028)
    loss = train(tf.constant(np.random.randint(0, len(cases), 32, dtype=np.int32)))
    if i % 100 == 0:
        print(i, float(loss), flush=True)
    if i in (999, 1599):
        export()
print("loss", float(loss), flush=True)
export()
