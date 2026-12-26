#!/usr/bin/env python3
"""verhidden.py OLD NEW [-w]     functions the debug table of OLD leaves out (frame pointer) and vermanifest.py could not find because they changed.
Splits the code without a row (vergaps.py) into functions and pairs them, in order and by likeness, with the functions of NEW that have a row
but no partner. -w appends the pairs to config/versions/OLD-NEW.tsv (kind code/numbers/order/same as in vercompare.py; `old` = no partner);
then run vermanifest.py. Library code and the assembly block are left out (ranges below)."""
import csv, difflib, os, re, struct, sys
old, new = sys.argv[1:3]; os.environ["U9_VER"] = old
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T = os.path.join(ROOT, "tools"); sys.path.insert(0, T)
import mcheck, ver
import vergaps, vercompare as vc
PT = os.path.join(ROOT, "config", "versions", f"{old}-{new}.tsv"); P = list(csv.DictReader(open(PT), delimiter="\t")); COL = list(P[0])
E, G = vc.PE(ver.ORIGS[old]), vc.PE(ver.ORIGS[new]); byte = lambda e, a, n: e.d[e.off(a):e.off(a) + n]
paired = {int(p["new"], 16) for p in P if p["new"] and p["old"]}; have = {r["cand"] for r in mcheck.load_manifest(ver.MANIFEST)}
N = sorted({(r["va"], r["size"], r["cand"]) for r in mcheck.load_manifest(os.path.join(ROOT, "config", "versions", new, "manifest.tsv") if new != ver.BASE else os.path.join(ROOT, "config", "manifest.tsv"))
            if r["kind"] == "func" and r["size"] and r["va"] not in paired and r["cand"] not in have})
LIB = max(int(p["old"], 16) for p in P if p["old"] and p["name"] and not p["name"].startswith("FUN_"))     # behind the last named function: C library
def split(a, end):
    """functions in [a, end): one ends at a ret or jmp that no earlier branch passes; behind it tables and fill up to the next 16"""
    while a < end:
        far, q, n = a, a, 0
        for i in vc.md.disasm(byte(E, a, end - a), a):
            n += 1; q = i.address + i.size
            if i.mnemonic[0] == "j" and i.op_str.startswith("0x"):
                t = int(i.op_str, 16)
                if a <= t < end and (i.mnemonic != "jmp" or t - q < 0x2000): far = max(far, t)
            if i.mnemonic in ("ret", "jmp") and i.address >= far: 
                m = re.match(r"dword ptr \[\w+\*4 \+ (0x[0-9a-f]+)\]", i.op_str)
                if not (m and int(m[1], 16) > q + 8): break
                far = max([far] + [v for k in range(64) for v in struct.unpack("<I", byte(E, int(m[1], 16) + 4 * k, 4)) if a <= v < int(m[1], 16)])
        z = q
        while z < end and a <= struct.unpack("<I", (byte(E, z + (-z % 4), 4) + b"\0" * 4)[:4])[0] < z: z += -z % 4 + 4
        yield a, z - a, n
        a = (z + 15) & ~15
        while a < end and byte(E, a, 16) in (b"\x90" * 16, b"\xcc" * 16): a += 16
O = []
for q, end, prev in vergaps.gaps():
    if end - q > 100000 or q > LIB or byte(E, q, 2) in (b"\xff\x25",) or byte(E, q, 6) == b"WVSU\x89%": continue      # assembly, import stubs
    O += [s for s in split(q, end)]
A = [(a, z, vc.norm(E, a, z)) for a, z, n in O]; B = [(a, z, vc.norm(G, a, z), c) for a, z, c in N]
m, w = len(A), len(B); S = [[0] * (w + 1) for _ in range(m + 1)]; C = {}
for x in range(m - 1, -1, -1):
    for y in range(w - 1, -1, -1):
        s = difflib.SequenceMatcher(None, A[x][2], B[y][2], autojunk=False); r = s.ratio() if s.real_quick_ratio() > .4 and s.quick_ratio() > .4 else 0
        C[x, y] = r; S[x][y] = max(S[x + 1][y], S[x][y + 1], S[x + 1][y + 1] + r if r > .45 else 0)
x = y = 0; R = []
nm = vc.names(new) if new != "119" else vc.names("119")
while x < m:
    if y < w and C[x, y] > .45 and S[x][y] == S[x + 1][y + 1] + C[x, y]:
        k = "same" if A[x][2] == B[y][2] else vc.kind(A[x][2], B[y][2]); R.append((k, A[x], B[y], C[x, y])); x += 1; y += 1
    elif y < w and S[x][y] == S[x][y + 1]: y += 1
    else: R.append(("old", A[x], None, 0)); x += 1
if __name__ == "__main__":
    for k, a, b, r in R: print(f"{k:8}{a[0]:X} {a[1]:5}  " + (f"{b[0]:X} {b[1]:5} {r:.2f} {b[3][:70]}" if b else ""))
    print(len(R), "functions", sum(a[1] for k, a, b, r in R), "bytes;", sum(1 for t in R if t[2]), "paired")
    if "-w" in sys.argv:
        hit = {f"{b[0]:X}" for k, a, b, r in R if b}; L = open(PT).read().rstrip("\n").split("\n")
        L = [l for l in L if not (l.startswith("new\t") and l.split("\t")[3] in hit)]                    # they were listed as only in NEW
        open(PT, "w").write("\n".join(L) + "\n")
        with open(PT, "a") as f:
            for k, a, b, r in R:
                d = dict.fromkeys(COL, ""); d.update(kind=k, old=f"{a[0]:X}", old_size=a[1])
                if b: d.update(new=f"{b[0]:X}", new_size=b[1], name=nm.get(b[0], ""))
                f.write("\t".join(str(d[c]) for c in COL) + "\n")
