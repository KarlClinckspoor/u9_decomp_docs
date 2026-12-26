#!/usr/bin/env python3
"""verlayout.py V NEW [CLASS]     layout changes behind the failing "numbers" functions of version V, short: per class the ranges of constants
of NEW with their difference in V (count of uses). Needs build/V/fail.tsv (verfail.py)."""
import capstone, collections, csv, difflib, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "tools"))
import mcheck, ver
old, new = sys.argv[1:3]; only = sys.argv[3] if len(sys.argv) > 3 else None
md = capstone.Cs(3, 4); X = {v: (ver.ORIGS[v], mcheck.sections(ver.ORIGS[v])) for v in (old, new)}
A = re.compile(r"0x([4-9a-f][0-9a-f]{5}|1[0-3][0-9a-f]{5})\b"); N = re.compile(r"\b0x[0-9a-f]+\b|\b\d+\b")
def ins(v, a, n): return [f"{i.mnemonic} {i.op_str}" for i in md.disasm(mcheck.read_bytes(*X[v], int(a, 16), int(n)), int(a, 16))]
P = {p["old"]: p for p in csv.DictReader(open(f"{ROOT}/config/versions/{old}-{new}.tsv"), delimiter="\t") if p["old"] and p["new"]}
C = collections.defaultdict(lambda: collections.defaultdict(collections.Counter)); F = collections.Counter(); loose = []
for l in open(os.path.join(ROOT, "build", old, "fail.tsv")):
    l = l.rstrip("\n").split("\t"); p = P.get(l[1])
    if l[0] != "numbers" or not p: continue
    c = l[5].split("::")[0] if "::" in l[5] else l[4]
    if only and only != c: continue
    F[c] += 1
    for x, y in zip(ins(new, p["new"], p["new_size"]), ins(old, p["old"], p["old_size"])):
        if x[0] == "j" or x.startswith("call 0x"): continue
        for g, h in zip(N.findall(x), N.findall(y)):
            g, h = int(g, 0), int(h, 0)
            if 0x400000 <= g < 0x1400000 and 0x400000 <= h < 0x1400000 and g % 0x1000 != h % 0x1000 and abs(g - h) > 0x200: continue
            if g != h: C[c][h - g][g] += 1
for c, n in F.most_common():
    t = []
    for d, v in sorted(C[c].items(), key=lambda q: -sum(q[1].values())):
        if d < -0x100000 or d > 0x100000: continue
        t.append(f"{min(v):X}..{max(v):X} {'-' if d < 0 else '+'}{abs(d):X} x{sum(v.values())}")
    print(f"{c} ({n}): " + "; ".join(t[:7]))
