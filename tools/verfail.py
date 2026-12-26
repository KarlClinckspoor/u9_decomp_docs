#!/usr/bin/env python3
"""verfail.py V     failing functions of version V (build/V/results.json) with kind of the pair, addresses, file and first difference; grouped by kind"""
import csv, json, os, re, sys
os.environ["U9_VER"] = sys.argv[1]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "tools"))
import objrel, mcheck, ver
F = {int(r["address"], 16): r for r in csv.DictReader(open(ver.INDEX), delimiter="\t")}
W = objrel.where(ver.build("candidate.exe")); fail = set(json.load(open(ver.build("results.json")))["fail_list"]); R = []
for r in mcheck.load_manifest(ver.MANIFEST):
    if r["name"] in fail:
        f = F.get(r["va"], {}); w = W.get(r["cand"]) or W.get("_" + r["cand"]) or (0, "?")
        R.append((f.get("kind", "-"), "%06X" % r["va"], f.get("new", ""), r["size"], w[1], f.get("name") or r["name"], r["cand"]))
for x in sorted(R): print("\t".join(map(str, x)))
