#!/usr/bin/env python3
"""vergaps.py V     code of version V that no row of functions.tsv covers (fill bytes and the tables behind a function left out), with the pair of its neighbours.
The function list comes from the debug table (FPO), which leaves out functions with a frame pointer and some small ones; a gap is a missed function or a table."""
import csv, os, re, struct, sys
os.environ["U9_VER"] = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "tools"))
import mcheck, ver
S = mcheck.sections(ver.ORIG); t = S[0]; T0, n = t[2], t[1]; D = mcheck.read_bytes(ver.ORIG, S, T0, n)
F = {int(r["address"], 16): (int(r["size"]), r["name"], r["new"]) for r in csv.DictReader(open(ver.INDEX), delimiter="\t")}
for r in mcheck.load_manifest(ver.MANIFEST):
    if r["kind"] == "func": F.setdefault(r["va"], (r["size"], r["name"], ""))
FILL = re.compile(rb"(?:\xcc|\x90|\x8b\xff|\x8d\x49\x00|\x8d\x64\x24\x00|\x8d\xa4\x24\x00\x00\x00\x00|\x8d\x9b\x00\x00\x00\x00|\x00)*")
def gaps():
    p, prev = T0, 0
    for a in sorted(F) + [T0 + n]:
        q = p
        while q < a:
            q = T0 + FILL.match(D, q - T0, a - T0).end()
            if q >= a: break
            v = struct.unpack_from("<I", D, q - T0)[0] if a - q >= 4 else 0
            if prev and prev <= v < prev + F[prev][0]:                   # jump table of the function before
                q += 4; tab = True; continue
            if D[q - T0] < 0x40 and q % 16 and prev and q < p + 0x400:   # index table
                q += 1; continue
            yield q, a, prev; break
        if a >= p: p, prev = a + F.get(a, (0,))[0], a
if __name__ == "__main__":
    tot = 0
    for q, a, prev in gaps():
        tot += a - q; print(f"{q:X}-{a:X} {a - q:7} B after {prev:X} = {F[prev][2] or '-'} {F[prev][1] if prev else ''}  {D[q - T0:q - T0 + 12].hex()}")
    print(tot, "bytes")
