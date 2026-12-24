#!/usr/bin/env python3
"""nearmiss_collect.py  -> model_eval/nearmiss.tsv + nearmiss_summary.txt   (R7.1, 2026-12-09)

Population: every function still unmatched in match/results.json that has a logged FAIL with a
score: build FAILs (match/candidate.exe), parked class-worker copies (parked/class_*), and the
2026-12-09 Q-eval run copies. Variant rows (FUN_xxxx_v1, _z1 ...) are skipped. Per function the
lowest-score FAIL attempt is rebuilt in a scratch copy of its directory (fresh attempts.csv, so no
budget or log is touched) and classified by match/nearmiss.py. Duplicates by VA keep the lowest score.
"""
import csv, glob, json, os, re, shutil, subprocess, sys
U9E = os.environ.get('U9E') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); M = f"{U9E}/match"; HERE = f"{U9E}/model_eval"
WORK = U9E   # copies must sit beside match/ (tools resolve ../toolchain); named match_nm_*, removed at the end
CLS = f"{M}/nearmiss.py"
res = json.load(open(f"{M}/results.json")); passed = set(res["pass_list"])
canon = re.compile(r"(FUN_[0-9a-fA-F]{8}|.*_[0-9A-Fa-f]{8})$")

def rows_for(d, f, func):
    sd = os.path.join(d, "scratch"); stem = os.path.splitext(os.path.basename(f))[0]
    cands = [os.path.join(sd, stem + ".tsv"), os.path.join(sd, re.sub(r"_\d+$", "", stem) + ".tsv"),
             os.path.join(sd, "rows.tsv")] + sorted(glob.glob(os.path.join(sd, "*.tsv")))
    for c in cands:
        if os.path.exists(c) and any(l.split("\t")[:2] == ["func", func] for l in open(c)):
            return c
    return None

cases = {}
def add(label, d, func, score, f, as_, va=None):
    key = va or func
    if key not in cases or score < cases[key]["score"]:
        cases[key] = dict(label=label, dir=d, func=func, score=score, file=f, as_=as_)

for fn in res["fail_list"]:
    add("build", M, fn, -1, None, None)
srcs = sorted(glob.glob(f"{HERE}/parked/class_*")) + sorted(glob.glob(f"{U9E}/match_eval_Q*"))
for d in srcs:
    a = os.path.join(d, "attempts.csv")
    if not os.path.exists(a): continue
    rs = list(csv.DictReader(open(a)))
    ok = {r["function"] for r in rs if r["result"] == "PASS"}
    for r in rs:
        fn = r["function"]
        if r["result"] != "FAIL" or fn in ok or fn in passed or not canon.match(fn): continue
        if not r["score"].strip().isdigit(): continue
        add(os.path.basename(d), d, fn, int(r["score"]), r["file"], r["as"])
# dedupe by VA (names differ across runs: FUN_004300a0 vs vf128_004300A0)
byva = {}
for c in cases.values():
    m = re.search(r"([0-9A-Fa-f]{6,8})$", c["func"]); va = m.group(1).upper().zfill(8) if m else c["func"]
    if c["label"] == "build":
        r = next((l.split("\t") for l in open(f"{M}/manifest.tsv") if l.split("\t")[1:2] == [c["func"]]), None)
        va = r[2].upper() if r else va
    if va not in byva or (c["score"] >= 0 and (byva[va]["score"] < 0 or c["score"] < byva[va]["score"])) :
        if byva.get(va, {}).get("label") == "build": continue   # the build's own FAIL wins
        byva[va] = c
os.makedirs(WORK, exist_ok=True)
out = []
copies = {}
for va, c in sorted(byva.items()):
    if c["label"] == "build":
        p = subprocess.run([sys.executable, CLS, c["func"], "candidate.exe"], cwd=M, capture_output=True, text=True)
    else:
        if c["dir"] not in copies:
            dst = os.path.join(WORK, "match_nm_" + os.path.basename(c["dir"]))
            if os.path.exists(dst) and os.environ.get("NM_REUSE"):
                copies[c["dir"]] = dst
            elif os.path.exists(dst): shutil.rmtree(dst)
        if c["dir"] not in copies:
            if os.path.exists(os.path.join(c["dir"], "try.py")):      # full run copy
                shutil.copytree(c["dir"], dst, symlinks=True)
            else:                                                       # partial: overlay on today's snapshot
                shutil.copytree(f"{U9E}/match_eval_snapshot", dst, symlinks=True)
                shutil.copytree(os.path.join(c["dir"], "scratch"), os.path.join(dst, "scratch"), dirs_exist_ok=True)
                for h in glob.glob(os.path.join(c["dir"], "*.h")):
                    shutil.copy(h, os.path.join(dst, "scratch"))
                if os.path.exists(os.path.join(c["dir"], "eval_stubs.cpp")):
                    shutil.copy(os.path.join(c["dir"], "eval_stubs.cpp"), os.path.join(dst, "src", "eval_stubs.cpp"))
            copies[c["dir"]] = dst
        w = copies[c["dir"]]
        open(os.path.join(w, "attempts.csv"), "w").write(open(f"{M}/attempts.csv").readline())
        rows = rows_for(w, c["file"], c["func"])
        cmd = [sys.executable, "try.py", c["file"], c["func"], "--quiet", "--note", "nearmiss"]
        if rows: cmd += ["--rows", rows]
        if c["as_"]: cmd += ["--as", c["as_"]]
        t = subprocess.run(cmd, cwd=w, capture_output=True, text=True)
        line = next((l for l in t.stdout.splitlines() if l.startswith(("PASS", "FAIL", "COMPILE", "LINK"))), (t.stdout + t.stderr)[-200:])
        stubs = os.path.join(w, "src", "eval_stubs.cpp")
        if line.startswith("LINK") and os.path.exists(stubs):   # old stubs vs code promoted since
            os.rename(stubs, stubs + ".off")
            open(os.path.join(w, "attempts.csv"), "w").write(open(f"{M}/attempts.csv").readline())
            t = subprocess.run(cmd, cwd=w, capture_output=True, text=True)
            line = next((l for l in t.stdout.splitlines() if l.startswith(("PASS", "FAIL", "COMPILE", "LINK"))), (t.stdout + t.stderr)[-200:])
            os.rename(stubs + ".off", stubs)
        if not line.startswith("FAIL"):
            out.append(dict(va=va, func=c["func"], label=c["label"], group="REBUILD:" + line.split(" ")[0], logged=c["score"]))
            print(va, c["func"], "rebuild:", line[:100]); continue
        p = subprocess.run([sys.executable, CLS, c["func"], ".try/cand.exe"] + ([rows] if rows else []),
                           cwd=w, capture_output=True, text=True)
    try:
        d = json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:
        out.append(dict(va=va, func=c["func"], label=c["label"], group="CLASSIFY_ERR", logged=c["score"]))
        print(va, c["func"], "classify error:", (p.stdout + p.stderr)[-200:]); continue
    d.update(label=c["label"], logged=c["score"]); out.append(d)
    print(va, d["func"], d["group"], d["flags"], "score", d["score"], "(logged", c["score"], ")")
cols = ["va", "func", "label", "size", "logged", "score", "group", "flags", "n_orig", "n_cand", "bytes_orig",
        "bytes_cand", "r", "m", "x", "stack", "const", "imm", "operand", "extra", "missing", "extra_mnem",
        "missing_mnem", "reg_map", "examples"]
with open(f"{HERE}/nearmiss.tsv", "w") as f:
    f.write("\t".join(cols) + "\n")
    for d in out:
        f.write("\t".join(json.dumps(d.get(k, "")) if isinstance(d.get(k), (dict, list)) else str(d.get(k, "")) for k in cols) + "\n")
print("wrote", len(out), "rows")
if not os.environ.get("NM_KEEP"):
    for dst in copies.values():
        shutil.rmtree(dst)
