#!/usr/bin/env python3
"""c2trace/predictor for a version: U9_VER=107 verpredict.py src/x.cpp NAME [A-B] [LINE] [-v]
Which counts of unused names in front of LINE (default: first #include) change the order of operands in function NAME (default range 0-65535).
Counts are added to those in the file: take existing padding out first."""
import os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here)
import vc5, ver
v = "-v" in sys.argv; a = [x for x in sys.argv[1:] if x != "-v"]
t = open(a[0], encoding="latin1").read().split("\n")
fl = [l for l in t[:5] if l.startswith("// vc5flags:")][:1]
k = int(a[3]) - 1 if len(a) > 3 else next(i for i, l in enumerate(t) if l.startswith("#include"))
head = fl + ["#define U9_VER " + ver.V]
d = tempfile.mkdtemp(prefix="pred", dir=ver.build("vt") if os.path.isdir(ver.build("vt")) else None)
f = d + "/" + os.path.basename(a[0]); open(f, "w", encoding="latin1").write("\n".join(head + t))
vc5.ensure_wineserver()
e = dict(vc5.ENV, PYTHONPATH=here)
sys.exit(subprocess.run([sys.executable, here + "/c2trace/predictor/predict.py", f, "--func", a[1], "--range", a[2] if len(a) > 2 else "0-65535", "--at", str(k + 1 + len(head)),
                         "--inc", os.path.join(ver.ROOT, "include")] + (["-v"] if v else []), env=e).returncode)
