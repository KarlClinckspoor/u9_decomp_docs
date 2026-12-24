#!/usr/bin/env python3
"""cand.py: untried classes for the next batch, from pool.py (read-only; safe while workers run).

  cand.py [--top 60] [--min-size 1]
Columns: class, methods, expected matches, mean miss risk (risk.py: size + float/loop/API/register marks), bytes,
largest method, kind, twins (classes whose methods have the same instruction sequence: give workers only one of them).
kind: easy = all <= 300 B, hard = largest 301..550, big = larger. Sorted by expected matches per unit of estimated cost
(a class costs a fixed start plus its methods, and a likely miss costs about twice a match).
Feed the pick to `CLASSES=a,b,... cycle.py prep <BATCH>` (order = worker order)."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cycle, risk, mcheck


def opt(n, d):
    return int(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d


by = {}
for l in cycle.sh(f"{cycle.PY} pool.py --tsv --top 100000 --max 4000", cwd=cycle.M).splitlines():
    r = l.split("\t")
    if len(r) >= 8 and not l.startswith("#") and "::" in r[7]:
        by.setdefault(r[7].split("::")[0], []).append((int(r[0], 16), int(r[1])))
done, rows, sigs = cycle.tried(), [], {}
for c, v in by.items():
    if c in done:
        continue
    rk = [risk.risk(a, s) for a, s in v]
    sig = tuple(sorted(tuple(i[2].split()[0] for i in mcheck.disasm(mcheck.ORIG, a, a + s)) for a, s in v))
    sigs.setdefault(sig, []).append(c)
    mx, by_ = max(s for _, s in v), sum(s for _, s in v)
    exp = sum(1 - x for x in rk)
    cost = 1.5 + sum((1 + x) * (1 + s / 400) for x, (_, s) in zip(rk, v))
    rows.append((exp / cost, c, len(v), exp, sum(rk) / len(rk), by_, mx, "easy" if mx <= 300 else "hard" if mx <= 550 else "big", sig))
rows.sort(key=lambda r: -r[0])
for k in ("easy", "hard", "big"):
    q = [r for r in rows if r[7] == k]
    print(f"# {k}: {len(q)} classes, {sum(r[2] for r in q)} methods, {sum(r[3] for r in q):.0f} expected matches")
for r in rows[:opt("--top", 60)]:
    tw = [x for x in sigs[r[8]] if x != r[1]]
    print(f"{r[1]}\t{r[2]}\t{r[3]:.1f}\t{100 * r[4]:.0f}%\t{r[5]}\t{r[6]}\t{r[7]}\t{'twins: ' + ','.join(tw)[:90] if tw else ''}")
