#!/usr/bin/env python3
"""Rank unmatched functions as matching targets. Always prints the filter it used.

Usage: pool.py [--min N] [--max N] [--top N] [--leaf] [--ready] [--no-eh] [--eh]
               [--class NAME] [--name SUBSTR] [--range LO-HI] [--sort value|bytes|callers|addr]
               [--tsv]

  --leaf       no callees at all
  --ready      every callee is already in manifest.tsv (func or stub row), so the
               function can link without new stubs
  --no-eh/--eh exclude/only functions with a /GX EH frame (ExceptionList in Ghidra C)
  --class      Ghidra class (e.g. Process, Class_00754310)
  --range      VA range, e.g. 5DD000-5DE000 (finish a cluster/TU)
  --sort value (default): bytes * log2(2+callers) * editor bonus; prefer clusters
               that already have matched neighbours

Columns: va size callers callees(unmatched) eh flags name. Flags: N = a manifest
neighbour within 0x200 (same TU likely), E = editor-subsystem name, D = documented name.
Callees include Win32/CRT imports ("EXT <name>" in the export); an import counts as
matched only when a stub row of that name exists, otherwise it needs a new stub.
Source: ../work/export/funcs.jsonl (Ghidra export) + manifest.tsv + results.json.
"""
import os, sys, json, math

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT = os.path.join(HERE, "..", "work", "export", "funcs.jsonl")
CACHE = os.path.join(HERE, ".try", "pool_cache.json")
CRT_START = 0x7108E0
EDITOR = ("World_", "Map", "Trigger", "Usecode", "Npc", "NPC", "Item", "Path", "Highway",
          "Spell", "Conversation", "Dialog", "Text", "Flx", "FLX", "Save", "Load", "Object",
          "Region", "Terrain", "Avatar", "Combat", "Weapon", "Armour", "Inventory")


def arg(name, default=None, cast=str):
    if name in sys.argv:
        return cast(sys.argv[sys.argv.index(name) + 1])
    return default


CACHE_V = 2   # bump when the cached record shape changes


def load_export():
    src_m = os.path.getmtime(EXPORT)
    if os.path.exists(CACHE):
        try:
            cache = json.load(open(CACHE))
        except ValueError:
            cache = {}
        if cache.get("v") == CACHE_V and cache.get("mtime") == src_m:
            return cache["funcs"]
    out = []
    with open(EXPORT) as f:
        for line in f:
            r = json.loads(line)
            if r.get("thunk") or r["name"].startswith(("Unwind@", "ehunwind_", "ehhandler_",
                                                     "Catch@")):
                continue
            va = int(r["addr"], 16)
            c = r.get("c") or ""
            callees, imports = [], []
            for x in (r.get("callees") or []):
                if x.startswith("EXT "):
                    imports.append(x[4:].strip())
                else:
                    callees.append(int(x, 16))
            out.append(dict(va=va, size=int(r["size"]), name=r["name"], ns=r.get("ns") or "",
                            callers=len(r.get("callers") or []),
                            callees=callees, imports=imports,
                            eh="ExceptionList" in c, source=r.get("source") or "",
                            warn=bool(r.get("warn"))))
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(dict(v=CACHE_V, mtime=src_m, funcs=out), open(CACHE, "w"))
    return out


def load_manifest():
    rows = []
    with open(os.path.join(HERE, "manifest.tsv")) as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) >= 5:
                rows.append((p[0], p[1], int(p[2], 16), int(p[3])))
    return rows


def main():
    if "-h" in sys.argv or "--help" in sys.argv:
        print(__doc__)
        return 0
    lo_s, hi_s = arg("--min", 1, int), arg("--max", 10**9, int)
    top = arg("--top", 40, int)
    cls, sub, rng = arg("--class"), arg("--name"), arg("--range")
    sort = arg("--sort", "value")
    funcs = load_export()
    import fnindex
    funcs = fnindex.index_apply(funcs, keep_missing=True)   # index = sizes/boundaries; export = hint
    man = load_manifest()
    in_man = {va for k, _, va, _ in man if k == "func"}          # 2026-12-21: a stub row (callee of matched code) is still an open function
    in_rows = {va for k, _, va, _ in man if k in ("func", "stub")}   # linkable callees
    stub_names = {name.lower() for k, name, _, _ in man if k == "stub"}
    func_vas = sorted(va for k, _, va, _ in man if k == "func")

    import bisect

    def has_neighbour(va):
        i = bisect.bisect_left(func_vas, va)
        for j in (i - 1, i):
            if 0 <= j < len(func_vas) and abs(func_vas[j] - va) <= 0x200:
                return True
        return False

    filt = [f"size {lo_s}-{hi_s}", "game code (< 0x%X)" % CRT_START, "not in manifest"]
    out = []
    for f in funcs:
        va, size = f["va"], f["size"]
        if va >= CRT_START or va in in_man or not (lo_s <= size <= hi_s):
            continue
        unmatched_callees = [c for c in f["callees"] if c not in in_rows]
        unmatched_callees += [i for i in f["imports"] if i.lower() not in stub_names]
        if "--leaf" in sys.argv and (f["callees"] or f["imports"]):
            continue
        if "--ready" in sys.argv and unmatched_callees:
            continue
        if "--no-eh" in sys.argv and f["eh"]:
            continue
        if "--eh" in sys.argv and not f["eh"]:
            continue
        if cls and f["ns"] != cls:
            continue
        if sub and sub.lower() not in f["name"].lower():
            continue
        if rng:
            a, b = (int(x, 16) for x in rng.split("-"))
            if not (a <= va < b):
                continue
        nb = has_neighbour(va)
        ed = any(k in f["name"] or k in f["ns"] for k in EDITOR)
        doc = not f["name"].startswith(("FUN_", "vf", "xtor_", "ctor_", "dtor_", "sref_")) \
            and "::" not in f["name"][:3]
        value = size * math.log2(2 + f["callers"]) * (1.5 if ed else 1) * (1.3 if nb else 1) \
            / (1 + 0.5 * len(unmatched_callees)) / (1.5 if f["eh"] else 1)
        out.append((f, unmatched_callees, nb, ed, doc, value))
    for flag, txt in (("--leaf", "leaf"), ("--ready", "all callees in manifest"),
                      ("--no-eh", "no EH"), ("--eh", "EH only")):
        if flag in sys.argv:
            filt.append(txt)
    if cls: filt.append(f"class {cls}")
    if sub: filt.append(f"name~{sub}")
    if rng: filt.append(f"range {rng}")
    key = {"value": lambda t: -t[5], "bytes": lambda t: -t[0]["size"],
           "callers": lambda t: -t[0]["callers"], "addr": lambda t: t[0]["va"]}[sort]
    out.sort(key=key)
    tot_b = sum(t[0]["size"] for t in out)
    print(f"# pool: {len(out)} functions, {tot_b:,} bytes | filter: {', '.join(filt)} | "
          f"sort {sort}")
    tsv = "--tsv" in sys.argv
    if not tsv:
        print(f"{'va':>8} {'size':>5} {'callr':>5} {'calle':>7} {'eh':>2} {'fl':3} name")
    for f, um, nb, ed, doc, v in out[:top]:
        fl = ("N" if nb else "") + ("E" if ed else "") + ("D" if doc else "")
        nm = (f["ns"] + "::" if f["ns"] and not f["name"].startswith(f["ns"]) else "") + f["name"]
        ncall = len(f["callees"]) + len(f["imports"])
        if tsv:
            print(f"{f['va']:08X}\t{f['size']}\t{f['callers']}\t{ncall}\t"
                  f"{len(um)}\t{int(f['eh'])}\t{fl}\t{nm}")
        else:
            print(f"{f['va']:08X} {f['size']:5d} {f['callers']:5d} "
                  f"{ncall:3d}({len(um):d}) {'EH' if f['eh'] else '':>2} {fl:3} {nm}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
