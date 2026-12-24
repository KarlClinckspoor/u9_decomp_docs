#!/usr/bin/env python3
"""classsweep.py [--validate-only]: decide class membership for every open game function (2026-12-21).

Builds on classfind.py (this-flow) and classify_free.py (method or free), and repeats until nothing changes.
Known classes: certain (vtable slot / ctor / dtor) + mangled symbols in manifest.tsv (func and stub rows) that name a
class of index/classes.tsv, or a worker-made model with >= 2 matched methods (a class without a vtable has no name in the exe).
Evidence for the class of function F:
  sym    a manifest symbol for F names the class
  flow   classfind.py votes (this passed in / out, global object), >= 2 votes and 75 %
  nbr    the nearest known functions on BOTH sides (<= 0x1000 bytes) are the same or related classes
  flow1  classfind.py with a single lone vote (weak alone)
  side   only the nearest known function on one side (<= 0x200 bytes), and F reads a field that class uses
  hint   classify_free's caller-class hint, kept only when a neighbour (either side) or a shared field agrees
Evidence that F takes `this`: ecx read at entry, or callers load ecx just before the call.
Kinds: method = class + takes this; infile = class file, but no sign of `this` (static or free helper next to the class);
  noclass = takes this, class unknown; free = positive evidence only (ecx unused AND callers seen that do not load ecx,
  or ecx+edx both arguments), no class file; unknown = the rest.
Validation: 5 folds; each hides RUNS of 6 consecutive known functions (open functions come in runs too).
Single clues measured below 80 % are not assignments: they go to the `guess` column and the function stays noclass/unknown.
Writes classsweep.tsv: va size kind class evidence precision guess (thunks and the rasterizer left out).  Run classify_free.py first."""
import bisect, collections, csv, json, os, random, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import classfind as C, progress as P

CLS = C.CLS; NAMES = set(C.parent) | set(CLS.values())
MODELS = set()                              # worker-made class models
_anc = {}
def anc(c):
    if c not in _anc: _anc[c] = set(C.ancestors(c))
    return _anc[c]
def rel(a, b): return a == b or a in anc(b) or b in anc(a)
def lower(a, b): return a if b in anc(a) else b                      # the derived one of two related classes

def lower_all(cs):
    c = cs[0]
    for x in cs[1:]: c = lower(c, x)
    return c

def symcls(s):
    m = re.match(r"^\?\?(?:_[A-Z]|[0-9A-Z])([A-Za-z_]\w*)@@", s) or re.match(r"^\?[A-Za-z_]\w*@([A-Za-z_]\w*)@@[A-DE-V]", s)
    return m.group(1) if m else None

def symbols():
    """manifest symbols -> class. Real classes (index) from func and stub rows; worker-made models (a class without a
    vtable has no name in the exe) from func rows, when the model has >= 2 matched methods."""
    d = collections.defaultdict(set); mm = collections.defaultdict(set); man = C.P.load_manifest()
    for r in man:
        k = symcls(r.get("sym") or r.get("cand") or "") if r["kind"] == "func" else None
        if k and k not in NAMES and r["va"] not in CLS: mm[k].add(r["va"])
    MODELS.update(k for k, v in mm.items() if len(v) >= 2)
    for k in MODELS:
        for va in mm[k]: d[va].add(k)
    for r in man:
        s = r.get("sym") or r.get("cand") or ""
        k = symcls(s) if r["kind"] in ("func", "stub") else None
        if k in NAMES: d[r["va"]].add(k)
    return {va: next(iter(ks)) for va, ks in d.items() if len(ks) == 1}

def fields(va, size):
    out = set(); this = {"ecx"}
    for i in C.md.disasm(C.TB[va - C.T0: va - C.T0 + size], va):
        for m in re.finditer(r"(byte|word|dword|qword) ptr \[(e\w\w) \+ (0x[0-9a-f]+|\d+)\]", i.op_str):
            if m[2] in this: out.add((int(m[3], 0), m[1]))
        ops = [o.strip() for o in i.op_str.split(",")]
        if i.mnemonic == "call": this -= {"eax", "ecx", "edx"}
        elif ops and ops[0] in C.REG:
            if i.mnemonic == "mov" and len(ops) == 2 and ops[1] in this: this.add(ops[0])
            elif i.mnemonic in C.WRITE: this.discard(ops[0])
    return out

STRONG = lambda ev: len(ev) >= 2 and ("flow" in ev or "flow1" in ev) or len(ev) >= 2 and "hint" in ev    # 2 independent clues agreeing

def sweep(funcs, sites, F, H, known0, methodish, rounds=12):
    """-> {va: (class, evidence)} for functions outside known0. Only two agreeing clues spread to later rounds;
    single clues are taken once, at the end, from known + spread functions."""
    known = dict(known0); got = {}
    order = sorted(va for va, _ in funcs)
    for rnd in range(rounds):
        V = C.votes_for(funcs, sites, known); K = [a for a in order if a in known]
        CF = collections.defaultdict(set)
        for a in K: CF[known[a]] |= F[a]
        new = {}; weak = {}
        for va in order:
            if va in known: continue
            ev = {}
            if va in methodish:
                b, n, _ = C.verdict(V.get(va, collections.Counter()))
                if b and n >= 2: ev["flow"] = b
                elif b: ev["flow1"] = b
            i = bisect.bisect_left(K, va); l = K[i - 1] if i else None; r = K[i] if i < len(K) else None
            lc = known[l] if l is not None and va - l <= 0x1000 else None
            rc = known[r] if r is not None and r - va <= 0x1000 else None
            if lc and rc and rel(lc, rc): ev["nbr"] = lower(lc, rc)
            fam = lambda c: set().union(CF.get(c, set()), *(CF.get(x, set()) for x in anc(c)))
            near = [(d, c) for d, c in ((va - l if lc else 9e9, lc), (r - va if rc else 9e9, rc)) if c]
            if "nbr" not in ev and near and va in methodish:
                d, c = min(near)
                if d <= 0x200 and F[va] & fam(c): ev["side"] = c
            h = H.get(va)
            if h and va in methodish and (any(rel(h, c) for _, c in near) or len(F[va] & fam(h)) >= 2): ev["hint"] = h
            if not ev: continue
            top = next(ev[k] for k in ("flow", "nbr", "flow1", "hint", "side") if k in ev)
            agree = [k for k, c in ev.items() if rel(c, top)]; against = [k for k in ev if k not in agree]
            if against and len(agree) <= len(against): continue               # contradictory: leave open
            c = lower_all([ev[k] for k in agree]) if not against else top
            (new if STRONG(agree) and not against else weak)[va] = (c, "+".join(agree) + ("-" + "-".join(against) if against else ""))
        if not new or rnd == rounds - 1:
            got.update(new); got.update(weak); break
        for va, x in new.items(): known[va] = x[0]; got[va] = x
    return got

def main():
    funcs, sites = C.collect(); size = dict(funcs); F = {a: fields(a, s) for a, s in funcs}
    hr = {int(r["va"], 16): r for r in csv.DictReader(open(os.path.join(HERE, "free_class.tsv")), delimiter="\t")}
    H = {a: r["class_hint"] for a, r in hr.items() if r["class_hint"]}
    sy = symbols(); known0 = {a: c for a, c in CLS.items() if a in size}
    known0.update({a: c for a, c in sy.items() if a in size and a not in known0})
    methodish = set(known0) | {a for a, r in hr.items() if r["edx_in"] != "True" and (r["ecx_in"] == "True" or (r["site_ecx"] and float(r["site_ecx"]) >= .5))}
    print(f"models without a vtable: {len(MODELS)} with {sum(c in MODELS for c in known0.values())} methods")
    print(f"known: {len(known0)} ({len(known0) - sum(a in CLS for a in known0)} from manifest symbols)")
    ks = sorted(known0); runs = [ks[i:i + 6] for i in range(0, len(ks), 6)]; random.Random(1).shuffle(runs)
    T = collections.defaultdict(lambda: [0, 0]); hid = 0
    for f in range(5):
        H1 = {a for r in runs[f::5] for a in r}; hid += len(H1)
        got = sweep(funcs, sites, F, H, {a: c for a, c in known0.items() if a not in H1}, methodish)
        for a in H1:
            if a in got: T[got[a][1]][0 if rel(got[a][0], known0[a]) else 1] += 1
    print("validation (hidden runs of 6), by evidence:"); prec = {}
    for k, (g, b) in sorted(T.items(), key=lambda x: -sum(x[1])):
        prec[k] = g / (g + b); print("  %-22s right %5d wrong %4d  %.1f %%" % (k, g, b, 100 * prec[k]))
    g = sum(x[0] for x in T.values()); b = sum(x[1] for x in T.values())
    print("  all: precision %.1f %%, found %.1f %% of %d hidden" % (100 * g / (g + b), 100 * (g + b) / hid, hid))
    if "--validate-only" in sys.argv: return
    got = sweep(funcs, sites, F, H, known0, methodish)
    passed = set(json.load(open(os.path.join(HERE, "results.json")))["pass_list"])
    done = {r["va"] for r in P.load_manifest() if r["kind"] == "func" and r["name"] in passed}
    n = collections.Counter(); z = collections.Counter(); rows = []
    for va, s in sorted(funcs):
        if va in done or C.ix[va]["grouping"] == "thunk" or P.ASM_RANGE[0] <= va < P.ASM_RANGE[1]: continue
        h = hr.get(va); se = float(h["site_ecx"]) if h and h["site_ecx"] else None
        if va in CLS: c, e = CLS[va], "certain"
        elif va in sy: c, e = sy[va], "sym"
        else: c, e = got.get(va, ("", ""))
        g = ""
        if e not in ("", "certain", "sym") and prec.get(e, 0) < .8: g, c, e = f"{c}({e} {prec.get(e, 0):.2f})", "", ""   # too weak: a guess
        if e in ("certain", "sym"): kind = "method"
        elif h is None: kind = "method" if c else "unknown"
        elif h["edx_in"] == "True" and h["ecx_in"] == "True": kind = "infile" if c else "free"
        elif va in methodish: kind = "method" if c else "noclass"
        elif c: kind = "infile"
        else: kind = "free" if h["ecx_in"] != "True" and se is not None and se < .3 else "unknown"
        conf = "certain" if e in ("certain", "sym") else ("" if not e else "%.2f" % prec.get(e, 0))
        rows.append((va, s, kind, c, e, conf, g)); k = (kind, "certain/sym" if e in ("certain", "sym") else e.split("-")[0]); n[k] += 1; z[k] += s
    with open(os.path.join(HERE, "classsweep.tsv"), "w") as o:
        o.write("va\tsize\tkind\tclass\tevidence\tprecision\tguess\n"); o.writelines("%08X\t%d\t%s\t%s\t%s\t%s\t%s\n" % r for r in rows)
    tot = collections.Counter(); tz = collections.Counter()
    for (k, e), v in n.items(): tot[k] += v; tz[k] += z[k, e]
    print("open functions:", len(rows))
    for k in sorted(tot): print("  %-8s %5d %9s B   %s" % (k, tot[k], format(tz[k], ","), ", ".join(f"{e or '-'} {v}" for (kk, e), v in n.most_common() if kk == k)))

if __name__ == "__main__":
    main()
