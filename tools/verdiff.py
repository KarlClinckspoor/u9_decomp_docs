#!/usr/bin/env python3
"""verdiff.py V1:ADDR V2:ADDR [SIZE]   instructions that differ between two original programs (addresses masked, jump targets not shown)"""
import sys, re, os, difflib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capstone, ver
from mcheck import load_manifest, sections, va_to_off
def L(x):
    v, a = x.split(":"); a = int(a, 16); f = ver.ORIGS[v] if v in ver.ORIGS else ver.ORIGS[int(v)]
    m = "config/manifest.tsv" if v == "119" else "config/versions/%s/manifest.tsv" % v
    n = int(sys.argv[3]) if len(sys.argv) > 3 else next(r["size"] for r in load_manifest(os.path.join(ver.ROOT, m)) if r["kind"] == "func" and r["va"] == a)
    d = open(f, "rb").read(); o = va_to_off(sections(f), a)
    return v, [(i.address, i.mnemonic + " " + ("" if i.mnemonic[0] == "j" or i.mnemonic == "call" else re.sub(r"0x[4-9a-f][0-9a-f]{5}\b", "A", i.op_str))) for i in capstone.Cs(3, capstone.CS_MODE_32).disasm(d[o:o + n], 0)]
(va, a), (vb, b) = L(sys.argv[1]), L(sys.argv[2]); n = 0
for t, i, j, k, l in difflib.SequenceMatcher(None, [x[1] for x in a], [x[1] for x in b], autojunk=False).get_opcodes():
    if t != "equal": print("---"); [print("  %s %4x %s" % ((va,) + x)) for x in a[i:j]]; [print("  %s %4x %s" % ((vb,) + x)) for x in b[k:l]]; n += j - i + l - k
print(n, "lines differ")
