#!/usr/bin/env python3
"""c2trace/ctrace.py for a version: U9_VER=105 verregs.py src/x.cpp [NAME]   the register allocator's log of the whole file, or of the functions whose symbol contains NAME (LIST, PICK, temporaries) to stdout"""
import os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, here + "/c2trace"]
import vc5, ver, ctrace
z = lambda p: "Z:" + os.path.abspath(p).replace("/", "\\")
d = tempfile.mkdtemp(prefix="regs", dir=os.path.dirname(ver.build("x")) or None)
try:
    r = ctrace.cc(z(sys.argv[1]), z(d + "/o.obj"), list(vc5.flags_for(sys.argv[1])) + ["/I" + z("include")], log=z(d + "/c2.log"), cwd=ver.ROOT)
    if r.returncode: sys.exit(r.stdout[-900:])
    t = open(d + "/c2.log", errors="replace").read()
    if len(sys.argv) > 2:
        import passes
        F = t.split("\nFUNC\n")[1:]; N = passes.names(d + "/o.obj")
        if len(F) != len(N): print("note: %d functions in the log, %d in the object" % (len(F), len(N)))
        t = "\n".join("== " + n + "\n" + f for n, f in zip(N, F) if sys.argv[2] in n)
    print(t)
finally:
    for f in os.listdir(d): os.remove(d + "/" + f)
    os.rmdir(d)
