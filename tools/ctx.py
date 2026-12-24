#!/usr/bin/env python3
"""Gather matching context for ONE function into a markdown document (stdout).

Usage: ctx.py <VA|name> [--neigh N] > scratch/ctx_<va>.md
  e.g.  uv run python ctx.py 0x5DD6B0 > scratch/ctx_5dd6b0.md

  VA      hex, with or without 0x (0x5DD6B0 / 5dd6b0)
  name    exact export name, or a unique substring (FUN_005dd6b0, vf04C)
  --neigh N   address window for TU neighbours (default 0x200)

Contents: identity + match status, callers/callees (with manifest status),
referenced globals and strings, TU neighbours, the Ghidra C body (OFTEN WRONG —
cross-check), the authoritative original disassembly, the current candidate
diff (if the function is in the manifest), and its attempts.csv history.
Sources: reference/export/funcs.jsonl, config/{globals,strings}.tsv,
manifest.tsv, results.json, candidate.exe, attempts.csv.
"""
import os, sys, json, csv, re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import mcheck, diff  # noqa: E402

EXPORT = os.path.join(HERE, 'reference', 'export', "funcs.jsonl")
GLOBALS = os.path.join(HERE, 'config', "globals.tsv")
STRINGS = os.path.join(HERE, 'config', "strings.tsv")


def arg(name, default=None, cast=str):
    if name in sys.argv:
        return cast(sys.argv[sys.argv.index(name) + 1])
    return default


def load_records():
    recs = {}
    with open(EXPORT) as f:
        for line in f:
            r = json.loads(line)
            recs[int(r["addr"], 16)] = r
    import fnindex                                   # index = sizes/boundaries; export = hint
    for va, r in list(recs.items()):
        e = fnindex.load().get(va)
        if e: r["size"] = e["size"]; r["end"] = "%08X" % e["end"]
    for va, e in fnindex.load().items():             # unused code is not in the export (2026-12-23)
        if va not in recs and e["grouping"] in ("dead", "unindexed"):
            recs[va] = dict(addr="%08X" % va, name=e["name"], size=e["size"], end="%08X" % e["end"], source="index (not in the Ghidra export)", unused=True)
    return recs


def unused_refs(r, recs):
    """callers, callees, globals, strings of a function the export does not have, from the original bytes"""
    import struct
    va, size = int(r["addr"], 16), int(r["size"]); secs = mcheck.sections(mcheck.ORIG)
    strs = load_tsv_names(STRINGS); cal, gl, st = [], [], []
    for a, b, t in mcheck.disasm(mcheck.ORIG, va, va + size):
        for x in re.findall(r"0x([0-9a-f]{6,8})", t):
            v = int(x, 16)
            if va <= v < va + size: continue
            if re.match(r"(call|j\w+)\s+0x", t): cal.append(v)
            elif v in strs: st.append(v)
            elif 0x72F000 <= v < 0x1400000: gl.append(v)
    u = lambda L: ["%08X" % v for v in dict.fromkeys(L)]
    r["callees"], r["globals"], r["strings"] = u(cal), u(gl), u(st)
    lo = 0x401000; tb = mcheck.read_bytes(mcheck.ORIG, secs, lo, 0x72E000 - lo); who = []
    starts = sorted(recs); import bisect
    i = tb.find(b"\xe8")
    while i >= 0 and i + 5 <= len(tb):
        if lo + i + 5 + struct.unpack_from("<i", tb, i + 1)[0] == va: who.append(starts[bisect.bisect(starts, lo + i) - 1])
        i = tb.find(b"\xe8", i + 1)
    r["callers"] = u(who)


def find_record(recs, key):
    k = key.lower().replace("0x", "")
    try:
        va = int(k, 16)
        if va in recs:
            return recs[va]
    except ValueError:
        pass
    hits = [r for r in recs.values() if r["name"].lower() == k]
    if not hits:
        hits = [r for r in recs.values() if k in r["name"].lower()]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise SystemExit(f"no export function matches {key!r}")
    raise SystemExit(f"{key!r} is ambiguous: " +
                     ", ".join(f"{r['name']}@{r['addr']}" for r in hits[:10]))


def load_tsv_names(path):
    out = {}
    if not os.path.exists(path):
        return out
    with open(path) as f:
        head = f.readline().rstrip("\n").split("\t")
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) >= len(head):
                out[int(p[0], 16)] = dict(zip(head[1:], p[1:]))
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args or "-h" in sys.argv or "--help" in sys.argv:
        print(__doc__)
        return 2
    neigh = arg("--neigh", 0x200, lambda s: int(s, 0))
    recs = load_records()
    r = find_record(recs, args[0])
    if r.get("unused"): unused_refs(r, recs)
    va, size = int(r["addr"], 16), int(r["size"])
    name = r["name"]

    man = mcheck.load_manifest(os.path.join(HERE, 'config', 'manifest.tsv'))
    man_by_va = {m["va"]: m for m in man}
    pass_set, fail_set = set(), set()
    rj = os.path.join(HERE, 'build', 'results.json')
    if os.path.exists(rj):
        res = json.load(open(rj))
        pass_set, fail_set = set(res["pass_list"]), set(res["fail_list"])

    def status(a):
        m = man_by_va.get(a)
        if m:
            if m["name"] in pass_set:
                return "matched"
            if m["name"] in fail_set:
                return "NEAR (fails byte compare)"
            return f"manifest {m['kind']}"
        return "unmatched"

    def ref(a):
        t = recs.get(a)
        nm = t["name"] if t else f"DAT_{a:08X}"
        return f"0x{a:08X} {nm} [{status(a)}]"

    print(f"# ctx: {name} @ 0x{va:08X} ({size} B)")
    print()
    m = man_by_va.get(va)
    state = status(va)
    print(f"- **status:** {state}" + (f" (manifest `{m['cand']}`)" if m else " (not in manifest)"))
    print(f"- proto: `{r.get('proto') or '?'}`  conv: `{r.get('conv') or '?'}`")
    if r.get("ns"):
        print(f"- class/namespace: `{r['ns']}`")
    print(f"- Ghidra source: {r.get('source') or '?'}  ok: {r.get('ok')}  "
          f"warn: {r.get('warn') or '-'}  callSites: {r.get('callSites')}  "
          f"dataRefs: {r.get('dataRefs')}")
    end = int(r["end"], 16) if r.get("end") else va + size - 1
    if end - va + 1 != size:   # export end is the LAST byte (inclusive)
        print(f"- **SIZE WARNING:** export end-addr = {end - va + 1} B but size field = {size} B")
    print()

    callers = [int(x, 16) for x in (r.get("callers") or [])]
    print(f"## Callers ({len(callers)})")
    for a in callers[:40]:
        print(f"- {ref(a)}")
    if len(callers) > 40:
        print(f"- … {len(callers) - 40} more")
    print()

    callees, imports = [], []
    for x in (r.get("callees") or []):
        (imports if x.startswith("EXT ") else callees).append(x)
    print(f"## Callees ({len(callees)} game + {len(imports)} import)")
    for x in callees:
        print(f"- {ref(int(x, 16))}")
    stub_names = {mm["name"].lower() for mm in man if mm["kind"] == "stub"}
    for x in imports:
        nm = x[4:].strip()
        tag = "stub exists" if nm.lower() in stub_names else "NEEDS STUB"
        print(f"- EXT {nm} [{tag}]")
    if not callees and not imports:
        print("- (none — leaf)")
    print()

    globs = load_tsv_names(GLOBALS)
    grefs = [int(x, 16) for x in (r.get("globals") or [])]
    print(f"## Globals referenced ({len(grefs)})")
    for a in grefs:
        g = globs.get(a)
        nm = g["name"] if g else "?"
        ty = f" ({g['type']}, {g['length']} B)" if g else ""
        mm = man_by_va.get(a)
        tag = f" [manifest {mm['kind']} `{mm['name']}`]" if mm else ""
        print(f"- 0x{a:08X} {nm}{ty}{tag}")
    if not grefs:
        print("- (none)")
    print()

    strs = load_tsv_names(STRINGS)
    srefs = [int(x, 16) for x in (r.get("strings") or [])]
    if srefs:
        print(f"## Strings referenced ({len(srefs)})")
        for a in srefs:
            s = strs.get(a)
            txt = s.get("string", "?") if s else "?"
            print(f"- 0x{a:08X} {txt!r}")
        print()

    print(f"## TU neighbours (±{neigh:#x})")
    near_man = [mm for mm in man if mm["kind"] == "func" and mm["va"] != va
                and abs(mm["va"] - va) <= neigh]
    for mm in sorted(near_man, key=lambda x: x["va"]):
        print(f"- manifest 0x{mm['va']:08X} {mm['name']} ({mm['size']} B) [{status(mm['va'])}]")
    near_exp = [t for a, t in recs.items() if a != va and abs(a - va) <= neigh
                and a not in man_by_va and not t.get("thunk")]
    for t in sorted(near_exp, key=lambda x: int(x["addr"], 16))[:12]:
        a = int(t["addr"], 16)
        print(f"- export   0x{a:08X} {t['name']} ({t['size']} B)")
    if not near_man and not near_exp:
        print("- (none)")
    print()

    print("## Ghidra C (OFTEN WRONG — cross-check against the bytes below)")
    print("```c")
    print((r.get("c") or "(no decompiled body)").replace("\r\n", "\n").strip())
    print("```")
    print()

    print(f"## Original disassembly (authoritative, {size} B)")
    print("```")
    oins = mcheck.disasm(mcheck.ORIG, va, va + size)
    for a, bs, text in oins:
        print(f"+{a - va:04x}  {bs.hex():<20} {text}")
    cov = sum(len(b) for _, b, _ in oins)
    if cov != size:
        print(f";; WARNING: disassembly covers {cov} B, expected {size} B (mid-instruction window?)")
    print("```")
    print()

    if m and m["kind"] == "func":
        exe = os.path.join(HERE, 'build', 'build/candidate.exe')
        if os.path.exists(exe):
            try:
                rows = diff.load(exe)
                row = next(x for x in rows if x["va"] == va)
                if "cand_va" in row:
                    score, pairs, oi, ni, on, nn = diff.diff_row(row, exe, rows)
                    print(f"## Current candidate diff (score {score})")
                    print("```")
                    print(diff.render(row, score, pairs, oi, ni, on, nn, color=False))
                    print("```")
                    print()
            except (SystemExit, StopIteration):
                pass

    log = os.path.join(HERE, 'build', 'attempts.csv')
    if os.path.exists(log):
        hist = [row for row in csv.DictReader(open(log)) if row.get("function") == name]
        if hist:
            print(f"## Attempt history ({len(hist)} rows, last 25)")
            print("```")
            for row in hist[-25:]:
                print(f"{row['time']}  {row['result']:<12} score {row['score']:<4} "
                      f"{row['file']}" + (f" as {row['as']}" if row.get("as") else "") +
                      (f"  [{row['flags']}]" if row.get("flags") else "") +
                      (f"  {row['note']}" if row.get("note") else ""))
            print("```")
    return 0


if __name__ == "__main__":
    sys.exit(main())
