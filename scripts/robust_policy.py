"""Compare first-stop rules on cached out-of-fold predictions only.
Each fruit contributes equally. Reorder without replacing any event in a trial.
"""

import json
import numpy as np
from pathlib import Path

R = Path("reports/antigravity_resume")
D = Path("../CoCo-training-cache/dual-core")
folds = json.loads((R / "folds.json").read_text())


def data(noise):
    out = []
    seen = set()
    for fold in folds:
        i = fold["fold"]
        s = np.load(R / f"Spatial8k_fold{i}.npz")
        old = np.load(D / f"legacy_fold{i}.npz")
        assert np.array_equal(s["indices"], old["indices"])
        metadata = json.loads((R / "development_events.json").read_text())
        assert all(
            metadata[j]["fruit"] == k and metadata[j]["label"] == t
            for j, k, t in zip(s["indices"], s["fruits"], s["labels"])
        )
        assert len(set(s["indices"])) == len(s["indices"])
        f = s["fruits"]
        assert set(f) == set(fold["outer_validation"]) and not set(f).intersection(
            fold["outer_train"]
        )
        assert not seen.intersection(f)
        seen.update(f)
        a = s["noisy_probabilities" if noise else "probabilities"]
        b = np.split(old["predictions"], 2)[noise]
        for key in sorted(set(f)):
            ix = np.flatnonzero(f == key)
            assert len(set(s["labels"][ix])) == 1
            groups = [
                list(ix[s["ridges"][ix] == r]) for r in sorted(set(s["ridges"][ix]))
            ]
            order = [g[j] for j in range(len(ix)) for g in groups if j < len(g)]
            out.append((key, int(s["labels"][ix[0]]), a[order], b[order]))
    assert len(out) == 109
    return out


def evaluate(noisy):
    names = [
        "previous",
        "leave_one_out",
        "unanimous_early",
        "legacy_majority",
        "majority_and_unanimous",
        "stable_and_unanimous",
    ]
    rows = data(noisy)
    rng = np.random.default_rng(20261215)
    outcomes = []
    for fruit, label, a, b in rows:
        count = 128
        idx = np.array([rng.permutation(len(a)) for i in range(count)])
        pred = np.full((6, count), -1, int)
        first = np.zeros(6)
        for n in [5, 7]:
            k = min(len(a), n)
            if k < 5:
                continue
            x, y = a[idx[:, :k]], b[idx[:, :k]]
            mean = x.mean(1)
            t = mean.argmax(1)
            vote = (x.argmax(2) == t[:, None]).sum(1)
            winners = (x.argmax(2) == t[:, None]) & (
                (x == x.max(2, keepdims=True)).sum(2) == 1
            )
            s = np.sort(mean, axis=1)
            sec = y.mean(1)
            margin = sec[np.arange(count), t] - np.max(
                np.where(np.eye(3)[t], -1, sec), axis=1
            )
            legacy = (y.argmax(2) == t[:, None]).sum(1)
            valid = (
                (s[:, -1] >= 0.65)
                & (s[:, -1] - s[:, -2] >= 0.20)
                & (vote >= 0.8 * k)
                & (margin > 0)
            )
            stable = np.ones(count, bool)
            for v in x, y:
                jack = v.sum(1)[:, None, :] - v
                stable &= np.all(
                    (jack.argmax(2) == t[:, None])
                    & (np.sort(jack, axis=2)[:, :, 2] > np.sort(jack, axis=2)[:, :, 1]),
                    axis=1,
                )
            policies = [
                valid,
                valid & stable,
                valid & (winners.sum(1) >= (k if k < 7 else 6)),
                valid & (legacy > k / 2),
                valid & (legacy > k / 2) & (vote == k if k < 7 else True),
                valid & (vote == k if k < 7 else True) & stable,
            ]
            for i, p in enumerate(policies):
                pred[i] = np.where((pred[i] < 0) & p, t, pred[i])
            if n == 5:
                first = (pred >= 0).mean(1)
        outcomes.append(
            np.stack(
                [
                    (pred == label).mean(1),
                    ((pred >= 0) & (pred != label)).mean(1),
                    first,
                ],
                axis=1,
            )
        )
    res = np.stack(outcomes)

    def metrics(v):
        ok, err, early = v.sum(0)
        return dict(
            fruits=len(v),
            coverage=(ok + err) / len(v),
            correct_when_decided=ok / (ok + err) if ok + err else None,
            wrong_per_fruit=err / len(v),
            correct_per_fruit=ok / len(v),
            decided_after_five=early / len(v),
        )

    labels = np.array([r[1] for r in rows])
    return {
        name: dict(
            all=metrics(res[:, i]),
            by_label={str(l): metrics(res[labels == l, i]) for l in range(3)},
        )
        for i, name in enumerate(names)
    }


if __name__ == "__main__":
    result = dict(
        scope="109 development fruits, 3 fruit-disjoint folds, 128 permutations per fruit. At most 7 existing events, no duplication within a trial. Conditional correctness is for decisions only. Selection analysis, no live gate, no historical test. Noise from cached stress predictions only.",
        clean=evaluate(0),
        noise15=evaluate(1),
    )
    Path("reports/robust_s3/validation.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    for cond in ("clean", "noise15"):
        for name in ("previous", "unanimous_early"):
            print(cond, name, result[cond][name]["all"])
            print(
                [
                    round(g["coverage"], 3)
                    for g in result[cond][name]["by_label"].values()
                ]
            )
