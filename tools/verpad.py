#!/usr/bin/env python3
"""Unused typedefs in front of the first #include: number of differing instructions of one function (tools/vertry.py) for each count.
  U9_VER=107 JOBS=2 verpad.py src/x.cpp OLDADDR COUNTS     COUNTS: 0-512:16,64000-65560:80
Symbol numbers wrap at 65536, so the range just below it is worth a look (SfxFile.cpp, TypeNames_Open.cpp)."""
import os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); src, addr, spec = sys.argv[1:4]
t = open(src, encoding="latin1").read(); L = t.split("\n"); k = next(i for i, l in enumerate(L) if l.startswith("#include"))
line = L[k]; at = "\n".join(L[:k + 1]); N = []
for p in spec.split(","):
    r, _, st = p.partition(":"); a, _, b = r.partition("-"); N += range(int(a), int(b or a) + 1, int(st or 1))
code = f"at={at!r}; h={(chr(10).join(L[:k]) + chr(10) if k else '')!r}; l={line!r}\n" \
       f"V=[('%d'%n,[(at,h+''.join('typedef int zsw%d;\\n'%i for i in range(n))+l)]) for n in {N!r}]\n"
with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f: f.write(code)
try:
    o = subprocess.run([sys.executable, here + "/vertry.py", src, addr, f.name], capture_output=True, text=True); G = {}
    for l in o.stdout.splitlines():
        a, _, b = l.partition(" ")
        if a.isdigit() and b.isdigit(): G.setdefault(int(a), []).append(int(b))
        elif not a.isdigit(): print(l[:200])
    for n in sorted(G): print(n, "lines:", *sorted(G[n])[:14], "..." if len(G[n]) > 14 else "")
    if o.stderr: print(o.stderr[-400:])
finally: os.unlink(f.name)
