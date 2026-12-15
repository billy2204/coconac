"""Train a small float32 event veto, separate from the frozen maturity network.

Fixed before fitting: 3 grouped folds, C=0.1, balanced classes, logit >= 0.
Require >=90% of development events retained, <=50% of noise events retained
and fewer nuisance files with >=5 events if any were present in validation.
Labels indicate recording source, not human-verified events or fruit maturity.
"""
from collections import Counter
import json
from pathlib import Path
import struct
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from evaluate_live_taps import F, R, sha

SOURCE = r"""
#include "live_taps.h"
#include <cstdio>
static int32_t pcm[48000];
static float y[48000], rms[3000], tmp[3000], w[3200], f[800];
static coco_resume::MelWork mel;
int main(){
  unsigned n;
  while(fread(&n,4,1,stdin)==1){
    if(n>48000 || fread(pcm,4,n,stdin)!=n) return 1;
    auto d=coco_live::detect(pcm,n,y,rms,tmp);
    if(d.overflow) return 2;
    fwrite(&d.count,4,1,stdout);
    for(unsigned i=0;i<d.count;++i){
      if(!coco_live::feature(y,n,d.onset[i],w,f,mel)) return 3;
      fwrite(f,4,800,stdout);
    }
  }
}
"""


def features(clips):
    with tempfile.TemporaryDirectory() as tmp:
        tool = Path(tmp)/"features"
        subprocess.run(["g++","-std=c++17","-O3","-ffp-contract=off","-I",str(F),
                        str(F/"assets.cpp"),"-x","c++","-","-o",str(tool)],input=SOURCE.encode(),check=True)
        data = subprocess.check_output([str(tool)],input=b"".join(
            struct.pack("<I",len(x))+x.tobytes() for x in clips.values()))
    at = 0
    windows, names = [], []
    for name in clips:
        n, = struct.unpack_from("<I",data,at)
        at += 4
        for _ in range(n):
            m = np.frombuffer(data, "<f4", 800, at).reshape(40,20)
            windows.append(np.r_[m[:,:5].mean(1),m[:,10:].mean(1)])
            names.append(name)
            at += 3200
    assert at == len(data)
    return np.array(windows), np.array(names)


def fit(x,y):
    scale = StandardScaler().fit(x)
    model = LogisticRegression(C=0.1, class_weight="balanced", max_iter=1000).fit(scale.transform(x),y)
    weights = model.coef_[0]/scale.scale_
    return weights.astype("f"), np.float32(model.intercept_[0]-weights @ scale.mean_)


def stats(names,keep):
    before = Counter(names)
    after = Counter(names[keep])
    return dict(events=len(names), retained=int(keep.sum()), files_with_events=len(before),
                files_retained=len(after), five_before=sum(v>=5 for v in before.values()),
                five_after=sum(v>=5 for v in after.values()))


def main():
    source = Path("reports/antigravity_resume")
    rows = json.loads((source/"development_events.json").read_text())
    folds = json.loads((source/"folds.json").read_text())
    noise = json.loads(Path("reports/robust_research/noise_provenance.json").read_text())["recordings"]
    clips, labels, groups, split = {}, {}, {}, {}
    fruits = {row["source"]:row["fruit"] for row in rows}
    fruit_hashes = {row["source"]:row["source_sha256"] for row in rows}
    for path, fruit in sorted(fruits.items()):
        assert sha(Path(path)) == fruit_hashes[path]
        x, rate = sf.read(path, dtype="int32")
        assert rate == 16000
        clips[path],labels[path],groups[path] = x,1,fruit
        split[path], = [f["fold"] for f in folds if fruit in f["outer_validation"]]
    for row in noise:
        path = row["path"]
        assert sha(Path(path)) == row["sha256"]
        x,rate = sf.read(path,dtype="float32")
        y = resample_poly(x,16000,rate)[:48000]
        clips[path] = np.rint(np.clip(y*32768,-32768,32767)).astype("<i4") * 65536
        labels[path],groups[path] = 0,row["src_file"]
        split[path] = {"1":0,"2":1,"3":2,"4":2,"5":3}[row["fold"]]
        assert (split[path]==3) == (row["role"]=="stress_only")
    for i in range(4):
        inside = {p for p in clips if split[p]==i}
        other = set(clips)-inside
        assert not {groups[p] for p in inside} & {groups[p] for p in other}
        assert not {fruit_hashes[p] for p in inside if p in fruits} & {fruit_hashes[p] for p in other if p in fruits}
    x,names = features(clips)
    y = np.array([labels[p] for p in names])
    fold = np.array([split[p] for p in names])
    keep = np.zeros(len(y),bool)
    results = {}
    for i in range(3):
        tr = (fold!=i)&(fold<3)
        va = fold==i
        w,b = fit(x[tr],y[tr])
        keep[va] = x[va]@w+b>=0
        results[i] = [stats(names[m],keep[m]) for m in (va&(y==1),va&(y==0))]
    pos = y==1
    neg = (y==0)&(fold<3)
    a,c = stats(names[pos],keep[pos]),stats(names[neg],keep[neg])
    passed = (a["retained"]>=0.90*a["events"] and c["retained"]<=0.5*c["events"]
              and (not c["five_before"] or c["five_after"]<c["five_before"]))
    report = dict(method="Grouped cross-validation by fruit and ESC source, pre-set zero logit",
                  limits="Recording-source proxies. Different microphones may confound the gate. No new fruit accuracy.",
                  folds_positive_negative=results,fruit_oof=a,noise_oof=c,passed=passed)
    if passed:
        w,b = fit(x[fold<3],y[fold<3])
        stress = fold==3
        keep[stress] = x[stress]@w+b>=0
        report["stress_noise_reused_for_diagnosis"] = stats(names[stress],keep[stress])
        target = F/"tap_gate_weights.h"
        values = [f"{float(t):.9e}f" for t in w]
        target.write_text("// Generated by scripts/train_tap_gate.py. No maturity labels.\n#pragma once\nnamespace coco_live {\n"
                          f"constexpr float kBias={float(b):.9e}f;\nconstexpr float kWeight[80]={{\n"+
                          "".join("  "+", ".join(values[i:i+4])+",\n" for i in range(0,80,4))+"};\n}\n")
        report["header_sha256"] = sha(target)
        deploy = x@w+b>=0
        report["smallest_abs_logit"] = float(np.min(np.abs(x@w+b)))
        report["deploy_counts_for_parity_only"] = {str(k):int(v) for k,v in Counter(names[deploy]).items()}
    (R/"tap_gate.json").write_text(json.dumps(report,indent=2)+"\n")
    report.pop("deploy_counts_for_parity_only",None)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
