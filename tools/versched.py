#!/usr/bin/env python3
"""c2trace/sched/sched.py for the older versions: U9_VER=118 versched.py ADDR src/x.cpp --at OFF [--all] [--pre|--post]   (offsets of OUR function)"""
import os, sys
here = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [here, here + "/c2trace/sched"]
import ver
from mcheck import load_manifest
import sched as X
row = next(r for r in load_manifest(ver.MANIFEST) if r["kind"] == "func" and r["va"] == int(sys.argv[1], 16))
def pick(h, src, obj):
    x = X.Q.E.Obj(obj); s = next(q for q in (row["cand"], "_" + row["cand"]) if q in x.fn)
    return (0, s, " " * row["size"], ""), x, x.fn[s]
X.pick_function = pick
_t = X.trace
def trace(src, base, fl=None, plain=False):
    fl = list(X.Q.t.vc5.flags_for(src)); _t(src, base, fl, plain)
X.trace = trace
X.main()
