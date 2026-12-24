#!/usr/bin/env python3
"""equiv_open.py -> model_eval/equiv_open.tsv   (2026-12-16: equivalence tier for near-misses)

Population: every open function (match/pool.py, not in the manifest, outside the hand-asm range 452CB0-490D70) that has a
worker file in match_eval_A*_sonnet / match_eval_R*_sonnet scratch/. Per function the closest file is picked with quick.py
(free compile + compare); functions whose best count is <= EQ_LIMIT (default 15) are rebuilt with try.py in a throwaway copy
of their run folder (fresh attempts.csv, no budget or log touched) and checked with equiv.py --try (EQ_SEEDS seeds, default 32).
Output columns: va hex run file quick_diff verdict coverage returns why. Rows are appended as they finish; a rerun skips VAs
already in the tsv (EQ_FRESH=1 starts over). EQUIV is a test, not a proof, and never a byte match.
"""
import glob, json, os, re, shutil, subprocess, sys
ME = os.path.dirname(os.path.abspath(__file__)); U9E = os.path.dirname(ME); M = f"{U9E}/match"
PY = sys.executable
LIMIT = int(os.environ.get("EQ_LIMIT", "15")); SEEDS = os.environ.get("EQ_SEEDS", "32")
OUT = f"{ME}/equiv_open.tsv"; TMP = f"{U9E}/match_eq_tmp"
COLS = ["va", "hex", "run", "file", "quick_diff", "verdict", "coverage", "returns", "why"]

def sh(cmd, cwd, timeout=1800):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout); return p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return "TIMEOUT"

pool = {}
for l in sh([PY, "pool.py", "--tsv", "--top", "100000", "--max", "100000"], M).splitlines():
    r = l.split("\t")
    if l[:1] != "#" and len(r) >= 8: pool[r[0][-6:].upper()] = int(r[1])
done = {l.split("\t")[2][-6:].upper() for l in open(f"{M}/manifest.tsv") if l.startswith("func\t")}
if os.environ.get("EQ_INDEX"):   # pool.py drops functions that have a stub row (most near-misses): take index/functions.tsv
    for l in open(f"{U9E}/index/functions.tsv"):
        r = l.split("\t")
        if r[0] != "address" and len(r) > 3 and not r[3].startswith("unindexed") and int(r[0], 16) < 0x7108E0:
            pool.setdefault(r[0][-6:].upper(), int(r[2]))
open_hex = {h for h in pool if h not in done and not (0x452CB0 <= int(h, 16) < 0x490D70)}

# 1. best file per function by quick.py
best = {}
runs = sorted(sum((glob.glob(f"{U9E}/match_eval_{g}_sonnet") for g in os.environ.get("EQ_RUNS", "A* R*").split()), []))   # EQ_RUNS="S*" etc.
for d in runs:
    files = glob.glob(f"{d}/scratch/*.cpp") + glob.glob(f"{d}/scratch/prior/*/*.cpp")
    byhex = {}
    for f in files:
        m = re.match(r"([0-9A-Fa-f]{6})(?:[_.]|$)", os.path.basename(f))
        if m and m.group(1).upper() in open_hex and "/prior/" not in f: byhex.setdefault(m.group(1).upper(), []).append(f)
    for h, fs in byhex.items():
        o = sh([PY, "../c2trace/quick.py", h] + [os.path.relpath(f, d) for f in sorted(fs)], d, timeout=600)
        for line in o.splitlines():
            m = re.match(r"(scratch/\S+\.cpp): .*?(?:(\d+) of \d+ instructions differ|(IDENTICAL))", line)
            if not m: continue
            n = 0 if m.group(3) else int(m.group(2))
            if h not in best or n < best[h][0]: best[h] = (n, d, m.group(1))
    print(f"scan {os.path.basename(d)}: {len(byhex)} open functions with files; best so far {len(best)}", flush=True)

todo = sorted((h, v) for h, v in best.items() if v[0] <= LIMIT)
print(f"{len(best)} open functions have a worker file; {len(todo)} at <= {LIMIT} differences", flush=True)
if os.environ.get("EQ_FRESH") or not os.path.exists(OUT): open(OUT, "w").write("\t".join(COLS) + "\n")
if os.environ.get("EQ_RETRY"):   # drop rows that did not reach a verdict, so they are tried again
    keep = [l for l in open(OUT) if l.startswith("va\t") or l.split("\t")[5] in ("EQUIV", "DIFF", "UNTESTED", "REBUILD:PASS")]
    open(OUT, "w").write("".join(keep))
seen = {l.split("\t")[1] for l in open(OUT) if not l.startswith("va\t")}

def rows_for(d, f, func):
    sd = os.path.join(d, "scratch"); stem = os.path.splitext(os.path.basename(f))[0]
    for c in [os.path.join(sd, stem + ".tsv"), os.path.join(sd, re.sub(r"_[^_]+$", "", stem) + ".tsv"),
              os.path.join(sd, "all.tsv")] + sorted(glob.glob(os.path.join(sd, "*.tsv"))):
        if os.path.exists(c) and any(l.split("\t")[:3][0:1] == ["func"] and l.split("\t")[2:3] and l.split("\t")[2].upper().endswith(func[-6:].upper()) for l in open(c)):
            return c
    return None

def write(h, run, f, n, verdict, cov="", ret="", why=""):
    with open(OUT, "a") as fo:
        fo.write("\t".join(map(str, ["00" + h, h, os.path.basename(run), f, n, verdict, cov, ret, str(why).replace("\t", " ").replace("\n", " ")[:300]])) + "\n")
    print(h, os.path.basename(run), f, n, verdict, cov, why if verdict != "EQUIV" else "", flush=True)

# 2. rebuild + equiv, one run copy at a time
byrun = {}
for h, (n, d, f) in todo:
    if h not in seen: byrun.setdefault(d, []).append((h, n, f))
for d, items in sorted(byrun.items()):
    if os.path.exists(TMP): shutil.rmtree(TMP)
    shutil.copytree(d, TMP, symlinks=True)
    open(f"{TMP}/attempts.csv", "w").write(open(f"{M}/attempts.csv").readline())
    open(f"{TMP}/BUDGET", "w").write("999\n")
    for h, n, f in items:
        func = "FUN_%08x" % int(h, 16)
        rows = rows_for(TMP, f, func)
        if rows:   # the func row name in the worker's tsv may differ (descriptive names): use it
            for l in open(rows):
                c = l.rstrip("\n").split("\t")
                if c[0] == "func" and len(c) > 2 and c[2].upper().endswith(h): func = c[1]; break
        cmd = [PY, "try.py", f, func, "--quiet", "--no-equiv", "--note", "equiv_open"] + (["--rows", rows] if rows else [])
        def attempt():
            t = sh(cmd, TMP)
            return next((l for l in t.splitlines() if l.startswith(("PASS", "FAIL", "COMPILE", "LINK"))), None), t
        line, t = attempt()
        stubs = os.path.join(TMP, "src", "eval_stubs.cpp")
        if line and line.startswith("LINK") and os.path.exists(stubs):   # worker stubs clash: let try.py auto-stub
            os.rename(stubs, stubs + ".off"); line, t = attempt(); os.rename(stubs + ".off", stubs)
        if not line:
            m = re.search(r"no manifest row matches|Traceback|error", t)
            write(h, d, f, n, "REBUILD:ERR", why=(m.group(0) + ": " if m else "") + t.strip()[-200:]); continue
        if not line.startswith("FAIL"):
            write(h, d, f, n, "REBUILD:" + line.split(" ")[0], why=line[:200]); continue
        p = sh([PY, "equiv.py", "--try", func, "--seeds", SEEDS, "--json"] + (["--rows", rows] if rows else []), TMP)
        try:
            j = json.loads([l for l in p.splitlines() if l.startswith("{")][-1])
            write(h, d, f, n, j.get("verdict"), j.get("coverage", ""), j.get("returns", ""), j.get("why", ""))
        except Exception:
            write(h, d, f, n, "EQ_ERR", why=p.strip()[-250:])
    shutil.rmtree(TMP)
print("done")
