#!/usr/bin/env python3
"""Generate progress pages from results.json (written by a full build.py run).

Usage:
  progress.py            write PROGRESS.md (here) and decomp/progress.md (tracked)
  progress.py --check    hook mode: fail if results.json is stale (sources or
                         manifest changed since the last full build) or if the
                         pass count dropped below baseline.json; raise the
                         baseline when it went up.

Never edit the generated pages by hand: re-run build.py.
"""
import os, sys, json, csv, collections

import vc5

ROOT = vc5.ROOT
INDEX = os.path.join(vc5.U9, "index", "functions.tsv")
REPO = os.path.dirname(os.path.dirname(vc5.U9))          # .../u9
TRACKED = os.path.join(REPO, "decomp", "progress.md")
ASM_RANGE = (0x452CB0, 0x490D70)                           # hand-written software rasterizer (tumap.RASTERIZER_RANGE)
CRT_START = 0x7108E0                                      # static CRT/library tail of .text
BINS = [(16, "<= 16 B"), (64, "17-64 B"), (256, "65-256 B"), (1024, "257-1024 B"),
        (10**9, "> 1024 B")]


def load_manifest():
    rows = []
    with open(os.path.join(ROOT, "manifest.tsv")) as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) >= 5:
                rows.append(dict(kind=p[0], name=p[1], va=int(p[2], 16), size=int(p[3]), cand=p[4]))
    return rows


def load_functions():
    out = []
    with open(INDEX, newline="") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            s = r.get("size") or ""
            if not s.isdigit() or r.get("grouping") in ("eh", "thunk", "fragment", "filler"):
                continue
            out.append((int(r["address"], 16), int(s), r.get("name", "")))
    return out


def bin_of(size):
    for lim, label in BINS:
        if size <= lim:
            return label


def compute(res):
    rows = load_manifest()
    passed = set(res["pass_list"])
    failed = set(res["fail_list"])
    funcs = load_functions()
    game = [f for f in funcs if f[0] < CRT_START]
    by_va = {r["va"]: r for r in rows if r["kind"] == "func"}

    tot_b = sum(s for _, s, _ in game)
    asm = [f for f in game if ASM_RANGE[0] <= f[0] < ASM_RANGE[1]]
    ap = os.path.join(ROOT, "asm_results.json")               # written by asmgen.py check
    aok = set(json.load(open(ap))["pass"]) if os.path.exists(ap) else set()
    import fnindex
    afn = fnindex.asm_functions()                             # maintainer 2026-12-22: listed blitters etc. count as assembly, never as C++
    asm += [f for f in game if f[0] in afn and not ASM_RANGE[0] <= f[0] < ASM_RANGE[1]]
    asm_b = sum(f[1] for f in asm)
    # code no index row covered until 2026-12-16 (mostly dead): assembly for now (deadgen.py; maintainer decision)
    dvas = {va for va, e in fnindex.load().items() if e["grouping"] in ("dead", "unindexed")}
    dp = os.path.join(ROOT, "dead_results.json")
    dok = set(json.load(open(dp))["pass"]) if os.path.exists(dp) else set()
    aok |= {va for va, k in afn.items() if (va in dok if k == "pure" else va in by_va and by_va[va]["name"] in passed)}
    asm_done = sum(f[1] for f in asm if f[0] in aok)
    # 2026-12-23 (maintainer): unused code is decompiled like the rest; until a function matches it is open, its bytes are only kept in dead.s
    tvas = {va for va, e in fnindex.load().items() if e["grouping"] == "deaddata"}
    tab = [f for f in game if f[0] in tvas]; tab_b = sum(f[1] for f in tab); tab_done = sum(f[1] for f in tab if f[0] in dok)
    dvas -= set(afn)
    dead = [f for f in game if f[0] in dvas]; dead_b = sum(f[1] for f in dead)
    dm = [f for f in dead if f[0] in by_va and by_va[f[0]]["name"] in passed]; dead_done = sum(f[1] for f in dm)
    stats = collections.OrderedDict((label, [0, 0, 0, 0, 0]) for _, label in BINS)
    clean_b = near_b = 0
    clean_n = near_n = 0
    for va, size, _ in game:
        st = stats[bin_of(size)]
        st[0] += 1
        st[1] += size
        r = by_va.get(va)
        if va in afn: pass
        elif r and r["name"] in passed:
            st[2] += 1; st[3] += size; clean_b += size; clean_n += 1
        elif r and r["name"] in failed:
            st[4] += 1; near_b += size; near_n += 1
    # four categories (maintainer 2026-12-16): byte-match, assembly, behaviour-match (equiv.py EQUIV), no-match
    ep = os.path.join(ROOT, "..", "model_eval", "equiv_open.tsv")
    eqv = set()
    if os.path.exists(ep):
        for l in open(ep):
            x = l.rstrip("\n").split("\t")
            if len(x) > 5 and x[5] == "EQUIV": eqv.add(int(x[0], 16))
    import glob, re                             # behave.py reports of the closest version (2026-12-22): newer than equiv_open.tsv, so they win
    for f in glob.glob(os.path.join(ROOT, "..", "model_eval", "behaviour", "00??????.md")):
        m = re.match(r"# Behaviour of [0-9A-F]+ \(\d+ B\): (\w+\??)", open(f).readline())
        if m and m[1] in ("EQUIV", "DIFF"): (eqv.add if m[1] == "EQUIV" else eqv.discard)(int(os.path.basename(f)[:8], 16))
    cat = collections.OrderedDict((k, [0, 0]) for k in ("byte-match", "assembly", "tables", "behaviour-match", "unused code", "no-match"))
    fcat = []   # (va, size, category) per game function, address order: progress page tile map
    for va, size, _ in game:
        r = by_va.get(va)
        if va in afn: k = "assembly" if va in aok else "behaviour-match" if va in eqv else "no-match"
        elif r and r["name"] in passed: k = "byte-match"
        elif ASM_RANGE[0] <= va < ASM_RANGE[1]: k = "assembly" if va in aok else "no-match"
        elif va in tvas: k = "tables" if va in dok else "no-match"
        elif va in eqv: k = "behaviour-match"
        elif va in dvas: k = "unused code"
        else: k = "no-match"
        cat[k][0] += 1; cat[k][1] += size
        fcat.append((va, size, k))
    data = [r for r in rows if r["kind"] in ("data", "bss")]
    data_b = sum(r["size"] for r in data if r["kind"] == "bss" or r["name"] in passed)
    near = [r for r in rows if r["name"] in failed]
    gvas, allvas = {f[0] for f in game}, {f[0] for f in funcs}
    pf = [r for r in rows if r["kind"] == "func" and r["name"] in passed]
    unindexed = [r for r in pf if r["va"] not in allvas]
    crt = [r for r in pf if r["va"] in allvas and r["va"] not in gvas]
    return dict(cat=cat, fcat=fcat, asm_n=len(asm), asm_b=asm_b, asm_done=asm_done, dead_n=len(dead), dead_mn=len(dm), tab_n=len(tab), tab_b=tab_b, tab_done=tab_done, dead_b=dead_b, dead_done=dead_done, pass_func=len(pf), unindexed=unindexed, crt_pass=crt,rows=rows, game_n=len(game), tot_b=tot_b, stats=stats, clean_b=clean_b,
                near_b=near_b, clean_n=clean_n, near_n=near_n, data_b=data_b, near=near,
                crt_n=len(funcs) - len(game), crt_b=sum(s for _, s, _ in funcs) - tot_b)


def render(res, c, private):
    L = []
    L.append("# u9.exe byte-match decomp: progress (GENERATED, do not edit)")
    L.append("")
    L.append(f"Generated by `analysis/u9exe/match/progress.py` from the full build of "
             f"{res['time']}. Re-run `build.py` to refresh.")
    L.append("")
    L.append(f"**Checked objects: {res['passed']} passed / {res['failed']} failed "
             f"(of {res['total']}).**")
    L.append("")
    pct = 100.0 * c["clean_b"] / c["tot_b"] if c["tot_b"] else 0
    L.append(f"**Game code byte-matched from C++: {c['clean_b']:,} / {c['tot_b']:,} bytes "
             f"({pct:.3f} %)**, {c['clean_n']} / {c['game_n']:,} functions; "
             f"near-matches add {c['near_b']:,} B ({c['near_n']} functions). "
             f"Data/bss objects: {c['data_b']:,} B. "
             f"(Game code = real functions below 0x{CRT_START:X}, no EH funclets/thunks; "
             f"the CRT tail, {c['crt_n']} functions / {c['crt_b']:,} B, is matched by retention later.)")
    cb, cd = c["tot_b"] - c["asm_b"] - c["dead_b"] - c["tab_b"], c["clean_b"] - c["dead_done"]
    L.append("")
    L.append("| part of the goal | done | bytes | % |")
    L.append("|---|---:|---:|---:|")
    L.append(f"| compiled C++ (matched from source) | {cd:,} | {cb:,} | {100.0 * cd / cb:.3f} % |")
    L.append(f"| hand-written assembly (software rasterizer, {c['asm_n']} functions; match/asm/rasterizer.s "
             f"assembles to the same bytes) | {c['asm_done']:,} | {c['asm_b']:,} | {100.0 * c['asm_done'] / c['asm_b']:.3f} % |")
    L.append(f"| unused code (nothing calls it; compiled C++, {c['dead_mn']:,} of {c['dead_n']:,} functions matched from source) | "
             f"{c['dead_done']:,} | {c['dead_b']:,} | {100.0 * c['dead_done'] / max(c['dead_b'], 1):.3f} % |")
    L.append(f"| jump tables and import stubs in the code section ({c['tab_n']}, kept as data in match/asm/dead.s) | "
             f"{c['tab_done']:,} | {c['tab_b']:,} | {100.0 * c['tab_done'] / max(c['tab_b'], 1):.3f} % |")
    both = c["clean_b"] + c["asm_done"] + c["tab_done"]
    L.append(f"| whole goal | {both:,} | {c['tot_b']:,} | {100.0 * both / c['tot_b']:.3f} % |")
    L.append("")
    L.append("| category | functions | bytes | % of game code |")
    L.append("|---|---:|---:|---:|")
    for k, (n, b) in c["cat"].items():
        L.append(f"| {k} | {n:,} | {b:,} | {100.0 * b / c['tot_b']:.3f} % |")
    L.append("")
    L.append("behaviour-match = equiv.py or behave.py EQUIV on the closest worker file (32-seed emulation test, not a proof; never a byte match).")
    gap = c["pass_func"] - c["clean_n"]
    if gap:
        L.append("")
        L.append(f"Passing func rows: {c['pass_func']}; {gap} are not in the game-code count above: "
                 f"{len(c['crt_pass'])} in the CRT tail and {len(c['unindexed'])} missing from the function "
                 f"index (" + ", ".join(f"0x{r['va']:X}" for r in c["unindexed"]) + "; their "
                 f"{sum(r['size'] for r in c['unindexed']):,} B are outside the game-code totals).")
    L.append("")
    L.append("| size class | functions | bytes | clean | clean bytes | % bytes | near |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for label, (n, b, mn, mb, nn) in c["stats"].items():
        p = 100.0 * mb / b if b else 0
        L.append(f"| {label} | {n:,} | {b:,} | {mn} | {mb:,} | {p:.2f} % | {nn} |")
    L.append("")
    L.append("## Near-matches (fail the byte compare; semantics believed identical)")
    L.append("")
    if c["near"]:
        L.append("| object | VA | size |")
        L.append("|---|---|---:|")
        for r in c["near"]:
            L.append(f"| {r['name']} | 0x{r['va']:X} | {r['size']} |")
    else:
        L.append("None.")
    L.append("")
    if private:
        L.append("## Matched objects")
        L.append("")
        kinds = collections.Counter(r["kind"] for r in c["rows"] if r["name"] in set(res["pass_list"]))
        L.append(", ".join(f"{k}: {v}" for k, v in sorted(kinds.items())))
        L.append("")
        L.append("Per-function detail: `uv run python build.py` output, `results.json`, "
                 "`attempts.csv` (try.py log).")
        L.append("")
    return "\n".join(L)


def check(res):
    """Hook mode. Returns exit code."""
    import glob
    cur = {os.path.basename(s): vc5.file_sha1(s)
           for s in sorted(glob.glob(os.path.join(ROOT, "src", "*.cpp")))}
    why = [w for w, bad in (("src/", cur != res.get("src_sha1")),
                            ("manifest.tsv", vc5.file_sha1(os.path.join(ROOT, "manifest.tsv")) != res.get("manifest_sha1")),
                            ("include/ or vc5.py flags", vc5.inputs_sha1() != res.get("inputs_sha1"))) if bad]
    if why:
        print(f"progress --check: results.json is stale ({', '.join(why)} changed since "
              "the last full build). Run: uv run python analysis/u9exe/match/build.py")
        return 1
    bpath = os.path.join(ROOT, "baseline.json")
    base = json.load(open(bpath)) if os.path.exists(bpath) else {"passed": 0}
    # compare by VA (names can be renamed); rows: name -> VA
    va_of = {}
    for l in open(os.path.join(ROOT, "manifest.tsv")):
        c = l.rstrip("\n").split("\t")
        if len(c) >= 3 and not l.startswith("#"):
            va_of.setdefault(c[1], c[2].upper())
    cur = {va_of.get(n, n) for n in res["pass_list"]}
    bvas = set(base.get("pass_vas") or [va_of.get(n, n) for n in base.get("pass_list", [])])
    lost = sorted(bvas - cur)
    if lost:
        print(f"progress --check: REGRESSION {len(lost)} baseline object(s) no longer pass "
              f"({res['passed']} passed now, baseline {len(bvas)}). Lost VAs: {', '.join(lost[:40])}")
        print("Fix it, or if intended, delete analysis/u9exe/match/baseline.json.")
        return 1
    union = bvas | cur
    if union != bvas or not os.path.exists(bpath):
        json.dump(dict(passed=len(union), pass_vas=sorted(union), time=res["time"]),
                  open(bpath, "w"), indent=1)
        print(f"progress --check: baseline raised to {len(union)} (union by VA)")
    print(f"progress --check: OK ({res['passed']}/{res['total']})")
    return 0


def main():
    rpath = os.path.join(ROOT, "results.json")
    if not os.path.exists(rpath):
        print("no results.json; run a full build.py first")
        return 1
    res = json.load(open(rpath))
    if "--check" in sys.argv:
        return check(res)
    c = compute(res)
    with open(os.path.join(ROOT, "PROGRESS.md"), "w") as f:
        f.write(render(res, c, private=True))
    if os.path.isdir(os.path.dirname(TRACKED)):
        with open(TRACKED, "w") as f:
            f.write(render(res, c, private=False))
    pct = 100.0 * c["clean_b"] / c["tot_b"] if c["tot_b"] else 0
    print(f"Byte coverage (game code): {c['clean_b']:,}/{c['tot_b']:,} B = {pct:.3f} % "
          f"| used C++ {100.0 * (c['clean_b'] - c['dead_done']) / (c['tot_b'] - c['asm_b'] - c['dead_b'] - c['tab_b']):.3f} %, "
          f"assembly {c['asm_done']:,}/{c['asm_b']:,} B, unused code {c['dead_mn']}/{c['dead_n']} fn {c['dead_done']:,}/{c['dead_b']:,} B, "
          f"whole goal {100.0 * (c['clean_b'] + c['asm_done'] + c['tab_done']) / c['tot_b']:.3f} % | progress pages written")
    print("Categories: " + " | ".join(f"{k} {n} fn {b:,} B ({100.0 * b / c['tot_b']:.2f} %)" for k, (n, b) in c["cat"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
