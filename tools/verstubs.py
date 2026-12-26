#!/usr/bin/env python3
"""verstubs.py V LOG     placeholders for the link of version V: takes the unresolved names from the log of a failed build, adds those with a
manifest row to config/versions/V/stubs.txt and prints the ones without a row (they need one, or a definition). Names that a source has begun
to define (LNK2005 against _verstubs.obj) are taken out."""
import os, re, sys
os.environ["U9_VER"] = V = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "tools"))
from mcheck import load_manifest
import ver
M = {}
for r in load_manifest(ver.MANIFEST): M.setdefault(r["cand"], r["kind"]); M.setdefault("_" + r["cand"], r["kind"])
p = os.path.join(ROOT, "config", "versions", V, "stubs.txt"); L = {}
if os.path.exists(p): L = dict(l.rstrip("\n").split("\t") for l in open(p) if l.strip() and l[0] != "#")
log = open(sys.argv[2], errors="replace").read(); no = set(); n0 = len(L)
for m in re.finditer(r'unresolved external symbol (?:".*" \((\S+)\)|(\S+))', log):
    s = m[1] or m[2]
    if s not in M: no.add(s); continue
    L[s] = "data" if M[s] in ("bss", "data") or re.search(r"@@[23]", s) else "func"
for m in re.finditer(r'LNK2005: (?:".*" \((\S+)\)|(\S+)) already defined', log):
    if "_verstubs" in log: L.pop(m[1] or m[2], None)
with open(p, "w") as f:
    f.write(f"# names only version {V} uses and no source defines; written by tools/verstubs.py\n" + "".join(f"{k}\t{v}\n" for k, v in sorted(L.items())))
print(f"{n0} -> {len(L)} placeholders; without a row: {len(no)}"); print("\n".join(sorted(no)))
