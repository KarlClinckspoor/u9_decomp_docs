#!/usr/bin/env python3
"""Does asmobj.py notice faults? Spoils one thing at a time in memory and expects the check to fail (2 s, needs a built 1.19f)."""
import contextlib, io, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asmobj, json
real = asmobj.pieces
def run(f):
    def p():
        P = real(); return [f(*x) if x[2] == "rast_452CB0" else x for x in P]
    asmobj.pieces = p; o = io.StringIO()
    with contextlib.redirect_stdout(o): r = asmobj.check()
    return r, o.getvalue().splitlines()
def byte(o, k, n, b, R, *x): return (o, k, n, b[:50000] + bytes([b[50000] ^ 1]) + b[50001:], {r: v for r, v in R.items() if not r <= 50000 < r + 4}, *x)
def name(o, k, n, b, R, *x):
    R = dict(R); r = next(r for r in R if R[r][0] == "?g_133697c@@3HA"); R[r] = ("?g_s5_1336014@@3HA", False); return (o, k, n, b, R, *x)
def allnames(o, k, n, b, R, *x): return (o, k, n, b, {r: ("?g_78f56c@@3HA", False) if v[0] == "?g_133697c@@3HA" else v for r, v in R.items()}, *x)
def private(o, k, n, b, R, *x):
    r = next(r for r in R if R[r][0] == ".bss"); b = bytearray(b); b[r] ^= 4; return (o, k, n, bytes(b), R, *x)
keep = os.path.join(asmobj.ROOT, "build", "asm_results.json"); old = open(keep).read(); bad = 0
try:
    for t, f, want in (("untouched", lambda *x: x, 0), ("one byte of code", byte, 1), ("one field with another name", name, 1), ("a global named wrongly throughout", allnames, 1), ("one private variable exchanged", private, 1)):
        r, o = run(f); good = r == want; bad += not good; print("ok  " if good else "MISSED", t, "|", o[1].strip()[:110] if len(o) > 1 else o[0][:60])
finally: open(keep, "w").write(old)
sys.exit(bad)
