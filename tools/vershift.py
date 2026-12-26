#!/usr/bin/env python3
"""vershift.py OLD NEW NAMEPART [MIN]     how members moved: every constant that differs between paired functions whose name contains NAMEPART,
as NEW -> OLD (difference) with count and examples. Reads the instructions side by side, so a real code change can give a false line."""
import capstone, collections, csv, difflib, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "tools"))
import mcheck, ver
old, new, part = sys.argv[1:4]; MIN = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0
md = capstone.Cs(3, 4); X = {v: (ver.ORIGS[v], mcheck.sections(ver.ORIGS[v])) for v in (old, new)}
A = re.compile(r"0x([4-9a-f][0-9a-f]{5}|1[0-3][0-9a-f]{5})\b"); N = re.compile(r"\b0x[0-9a-f]+\b|\b\d+\b")
def ins(v, a, n): return [f"{i.mnemonic} {i.op_str}" for i in md.disasm(mcheck.read_bytes(*X[v], int(a, 16), int(n)), int(a, 16))]
C, S = collections.defaultdict(collections.Counter), {}
for p in csv.DictReader(open(f"{ROOT}/config/versions/{old}-{new}.tsv"), delimiter="\t"):
    if part not in (p["name"] or "") or not p["old"] or not p["new"]: continue
    x, y = ins(new, p["new"], p["new_size"]), ins(old, p["old"], p["old_size"])
    k = lambda L: [N.sub("#", s) if s[0] != "j" else s.split()[0] for s in L]
    for op, i, j, a, b in difflib.SequenceMatcher(None, k(x), k(y), autojunk=False).get_opcodes():
        if op != "equal": continue
        for s, t in zip(x[i:j], y[a:b]):
            if s[0] == "j" or s.startswith("call 0x"): continue
            for u, v in zip(N.findall(s), N.findall(t)):
                u, v = int(u, 0), int(v, 0)
                if u >= MIN and not A.fullmatch(hex(u)): C[u][v] += 1; S.setdefault((u, v), set()).add(p["new"])
for u in sorted(C):
    print(f"{u:#8x} -> " + ", ".join(f"{v:#x} ({v - u:+#x}) x{n} [{' '.join(sorted(S[u, v])[:3])}]" for v, n in C[u].most_common(3)))
