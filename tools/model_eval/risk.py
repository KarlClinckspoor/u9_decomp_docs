#!/usr/bin/env python3
"""risk.py: chance that a worker misses a function, from its size and code (fitted on the Z batches' attempts.csv).
risk(va, size) -> 0..1. `risk.py fit` refits the table below from match_eval_Z*_sonnet and prints it."""
import os, re, sys
ME = os.path.dirname(os.path.abspath(__file__)); M = os.path.join(os.path.dirname(ME), "match")
sys.path.insert(0, M)
import mcheck
SIZES = (50, 200, 300, 550, 1100)


def key(va, size):
    os.chdir(M)
    ins = mcheck.disasm(mcheck.ORIG, va, va + size)
    t = "\n".join(i[2] for i in ins)
    pats = bool(re.search(r"^f(?!s:)", t, re.M)) or bool(re.search(r"^call\s+DWORD PTR ds:", t, re.M)) or any(
        (m := re.match(r"j\w+\s+0x([0-9a-f]+)", i[2])) and va <= int(m[1], 16) <= i[0] for i in ins)
    regs = all(re.search(rf"^push\s+{r}$", t, re.M) for r in ("ebx", "esi", "edi", "ebp"))
    return sum(size > s for s in SIZES), int(pats) + int(regs)


TABLE = {(0, 0): (2, 212), (0, 1): (0, 4), (1, 0): (24, 288), (1, 1): (16, 63), (1, 2): (3, 7), (2, 0): (15, 113), (2, 1): (10, 38), (2, 2): (7, 11), (3, 0): (2, 15), (3, 1): (10, 18), (3, 2): (11, 14), (4, 0): (1, 3), (4, 1): (4, 5), (4, 2): (6, 8), (5, 2): (3, 3)}
# (size bucket, number of risk marks) -> (missed, tried); filled by `fit`


def risk(va, size):
    b, k = key(va, size)
    miss, n = TABLE.get((b, k), (0, 0))
    same = [v for (bb, _), v in TABLE.items() if bb == b]
    prior = sum(v[0] for v in same) / max(1, sum(v[1] for v in same)) if same else 0.9
    return (miss + 8 * prior) / (n + 8)     # small cells lean on their size bucket


if __name__ == "__main__" and sys.argv[1:] == ["fit"]:
    import csv, glob, collections
    F = {}
    for p in glob.glob(f"{ME}/../match_eval_Z*_sonnet/attempts.csv"):
        for r in csv.DictReader(open(p)):
            m = re.fullmatch(r"fun_([0-9a-f]{8})", (r["function"] or "").lower())
            if m and r["size"] and not (r["note"] or "").startswith("lead"):
                d = F.setdefault(m[1], [int(r["size"]), False]); d[1] |= r["result"] == "PASS"
    T = collections.defaultdict(lambda: [0, 0])
    for va, (s, ok) in F.items():
        c = T[key(int(va, 16), s)]; c[0] += not ok; c[1] += 1
    print("TABLE = {" + ", ".join(f"{k}: ({v[0]}, {v[1]})" for k, v in sorted(T.items())) + "}")
