#!/usr/bin/env python3
"""vermergerows.py V     collects the rows of the workers (build/V/w_*/extra.tsv) into config/versions/V/extra.tsv; rows already there stay;
prints names that two files place at different addresses (the first one is kept)."""
import glob, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); V = sys.argv[1]; p = f"{ROOT}/config/versions/{V}/extra.tsv"; out = {}; names = {}; n0 = 0
for f in [p] + sorted(glob.glob(f"{ROOT}/build/{V}/w_*/extra.tsv")):
    if not os.path.exists(f): continue
    for l in open(f):
        r = l.rstrip("\n").split("\t")
        if l[0] == "#" or len(r) < 5: continue
        if r[4] in out:
            if int(out[r[4]][2], 16) != int(r[2], 16): print("CONFLICT", r[4], out[r[4]][2], r[2], os.path.relpath(f, ROOT))
            continue
        if r[0] == "func" and names.setdefault(r[1], r[4]) != r[4]: r[1] += "_" + r[2].lstrip("0")
        out[r[4]] = r
    if f == p: n0 = len(out)
open(p, "w").write("# kind\torig_name\torig_va\tsize\tcand_sym\n" + "".join("\t".join(r) + "\n" for r in out.values())); print(f"{n0} -> {len(out)} rows")
