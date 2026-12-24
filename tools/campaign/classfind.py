"""classfind.py: assign a class to methods whose class is unknown, from how `this` (ecx) flows in the original bytes.

Truth ("certain"): vtable slots of exactly one class, constructors/destructors (index/classes.tsv).
Signals, each a vote for a class:
  in     a method of class K calls F with its own `this` still in ecx            -> F is a K method (or K's base)
  out    F calls a method of K with its own `this`                              -> F is K or derived from K
  glob   F is called with `mov ecx, G` where G is a global object of class K    -> K
         (G's class: some call with `mov ecx, G` targets a certain K method)
`this` is tracked linearly from the entry: registers copied from ecx (mov r, ecx / mov r, esi...) until rewritten;
calls clobber eax/ecx/edx. Branches are ignored (approximate).
Verdict: best class if it has >= 2 votes and >= 75 % of the votes (or 1 vote and no other class).

  classfind.py            write classfind.tsv for open functions without a certain class; print validation
Validation: the same procedure on functions whose class is certain, their own truth hidden.
"""
import os, sys, re, csv, json, collections, bisect
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mcheck, capstone, fnindex, progress as P

secs = mcheck.sections(mcheck.ORIG)
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.detail = False
T = [x for x in secs if x[0] == ".text"][0]; T0 = T[2]
TB = mcheck.read_bytes(mcheck.ORIG, secs, T0, P.CRT_START - T0)
ix = fnindex.load()

# ---- certain classes
certain = collections.defaultdict(set); parent = {}
for r in csv.DictReader(open(os.path.join(HERE, "..", "index", "classes.tsv")), delimiter="\t", quoting=csv.QUOTE_NONE):
    parent[r["class"]] = r["parent"] or ""
    for m in (r["methods(slot:address:name)"] or "").split(";"):
        p = m.split(":")
        if len(p) >= 2 and re.fullmatch(r"[0-9A-F]{8}", p[1]): certain[int(p[1], 16)].add(r["class"])
    for c in (r["ctors"] or "").split(",") + (r["dtors"] or "").split(","):
        c = c.strip("?")
        if re.fullmatch(r"[0-9A-F]{8}", c): certain[int(c, 16)].add(r["class"])

def ancestors(c):
    out = []; x = parent.get(c, "")
    while x and x not in out and len(out) < 16: out.append(x); x = parent.get(x, "")
    return out

def base_of(classes):
    """several classes share a slot: the one that is an ancestor of all the others."""
    cs = set(classes)
    for c in cs:
        if all(o == c or c in ancestors(o) for o in cs): return c
    return None
CLS = {}
for va, cs in certain.items():
    c = next(iter(cs)) if len(cs) == 1 else base_of(cs)
    if c: CLS[va] = c

WRITE = ("mov", "lea", "pop", "xor", "add", "sub", "and", "or", "movzx", "movsx", "inc", "dec", "shl", "shr", "sar",
         "imul", "neg", "not", "xchg", "sbb", "adc", "setne", "sete", "cmove")
REG = {"eax", "ebx", "ecx", "edx", "esi", "edi", "ebp"}

def calls_with_this(va, size):
    """[(call target, ecx_is_this, ecx_imm)] in function order."""
    out = []; this = {"ecx"}; calls_with_this._imm = None
    for i in md.disasm(TB[va - T0: va - T0 + size], va):
        m = i.mnemonic; ops = [o.strip() for o in i.op_str.split(",")]
        if m == "call":
            imm = getattr(calls_with_this, "_imm", None)
            if ops[0].startswith("0x"): out.append((int(ops[0], 16), "ecx" in this, imm))
            this -= {"eax", "ecx", "edx"}; calls_with_this._imm = None; continue
        if m in ("ret", "jmp") and ops and not ops[0].startswith("0x"): continue
        if not ops or ops[0] not in REG: continue
        d = ops[0]
        if m == "mov" and len(ops) == 2 and ops[1] in REG:
            (this.add(d) if ops[1] in this else this.discard(d))
        elif m == "xchg" and len(ops) == 2 and ops[1] in REG:
            a, b = d in this, ops[1] in this; this.discard(d); this.discard(ops[1])
            if a: this.add(ops[1])
            if b: this.add(d)
        elif m in WRITE:
            this.discard(d)
        if d == "ecx":
            calls_with_this._imm = int(ops[1], 16) if m == "mov" and len(ops) == 2 and ops[1].startswith("0x") else None
    return out

def collect():
    funcs = [(va, e["size"]) for va, e in ix.items()
             if e["grouping"] not in ("eh", "fragment", "filler", "dead", "unindexed") and va < P.CRT_START]
    sites = {}
    for va, size in funcs: sites[va] = calls_with_this(va, size)
    return funcs, sites

def votes_for(funcs, sites, known):
    """{va: Counter(class -> votes)} using only `known` (va -> class) as evidence."""
    V = collections.defaultdict(collections.Counter); G = collections.defaultdict(collections.Counter)
    for va, _ in funcs:
        for t, this, imm in sites[va]:
            if imm is not None and t in known: G[imm][known[t]] += 1
    gcls = {g: c.most_common(1)[0][0] for g, c in G.items() if len(c) == 1}
    for va, _ in funcs:
        k = known.get(va)
        for t, this, imm in sites[va]:
            if this and k: V[t]["in:" + k] += 1                 # caller K passes its this to t
            if this and t in known: V[va]["out:" + known[t]] += 1   # va passes its this to a K method
            if imm is not None and imm in gcls: V[t]["glob:" + gcls[imm]] += 1
    return V

def verdict(c):
    tot = collections.Counter()
    for k, n in c.items(): tot[k.split(":", 1)[1]] += n
    if not tot: return None, 0, ""
    best, n = tot.most_common(1)[0]; all_ = sum(tot.values())
    ok = (n >= 2 and n >= 0.75 * all_) or (n == 1 and all_ == 1)
    return (best if ok else None), n, ",".join("%s=%d" % kv for kv in c.most_common(4))

def clusters(funcs, sites, methodish):
    """union-find over `this` passed caller -> callee between method-like functions."""
    par = {}
    def f(x):
        while par.setdefault(x, x) != x: par[x] = par[par[x]]; x = par[x]
        return x
    for va, _ in funcs:
        if va not in methodish: continue
        for t, this, imm in sites[va]:
            if this and t in methodish and t != va: par[f(va)] = f(t)
    comp = collections.defaultdict(list)
    for va in methodish: comp[f(va)].append(va)
    return comp

def propagate(funcs, sites, known0, methodish, rounds=6):
    known = dict(known0); added = {}
    for _ in range(rounds):
        V = votes_for(funcs, sites, known); new = 0
        for va, c in V.items():
            if va in known or va not in methodish: continue
            b, n, why = verdict(c)
            if b: known[va] = b; added[va] = (b, n, why); new += 1
        if not new: break
    return known, added

def main():
    funcs, sites = collect()
    # validation: hide each certain function's own class (votes from others only; own entry removed)
    V = votes_for(funcs, sites, CLS)
    right = wrong = none = 0; wrong_ex = []
    for va, c in CLS.items():
        if va not in sites: continue
        cc = collections.Counter({k: n for k, n in V.get(va, {}).items()})
        b, n, why = verdict(cc)
        if b is None: none += 1
        elif b == c or b in ancestors(c) or c in ancestors(b): right += 1
        else: wrong += 1; wrong_ex.append(("%X" % va, c, b))
    print("validation on %d certain methods: right %d, wrong %d, no verdict %d  -> precision %.1f %%, recall %.1f %%" % (
        right + wrong + none, right, wrong, none, 100.0 * right / max(right + wrong, 1), 100.0 * right / max(right + wrong + none, 1)))
    print("  wrong examples:", wrong_ex[:6])
    # methodish: reads ecx at entry (classify_free) or certain
    hintrows = {int(r["va"], 16): r for r in csv.DictReader(open(os.path.join(HERE, "free_class.tsv")), delimiter="\t")}
    methodish = set(CLS) | {va for va, r in hintrows.items() if r["ecx_in"] == "True" and r["edx_in"] != "True"}
    known0 = dict(CLS); known0.update({va: r["class_hint"] for va, r in hintrows.items() if r["class_hint"] and va not in CLS})
    known, added = propagate(funcs, sites, known0, methodish)
    comp = clusters(funcs, sites, methodish)
    cl_of = {}
    for root, members in comp.items():
        names = collections.Counter(known[m] for m in members if m in known)
        cid = "%X" % min(members)
        cl_of.update({m: (cid, len(members), names.most_common(1)[0][0] if names else "", len(names)) for m in members})
    # cluster purity on certain classes (inheritance-related names count as consistent)
    bad = tot = 0
    for root, members in comp.items():
        cs = {CLS[m] for m in members if m in CLS}
        if len(cs) >= 2:
            tot += 1
            if not base_of(cs) and not any(all(o == c or c in ancestors(o) or o in ancestors(c) for o in cs) for c in cs): bad += 1
    print("clusters: %d with >= 2 certain classes, %d of them mix unrelated classes" % (tot, bad))
    # targets: open functions without a certain class
    res = json.load(open(os.path.join(HERE, "results.json"))); passed = set(res["pass_list"])
    by = {r["va"]: r for r in P.load_manifest() if r["kind"] == "func"}
    hint = {int(r["va"], 16): r for r in csv.DictReader(open(os.path.join(HERE, "free_class.tsv")), delimiter="\t")}
    rows = []
    for va, size in sorted(funcs):
        if va in CLS or (by.get(va) and by[va]["name"] in passed) or P.ASM_RANGE[0] <= va < P.ASM_RANGE[1]: continue
        h = hint.get(va, {})
        b, n, why = added.get(va, (None, 0, ""))
        cid, csz, cname, cnames = cl_of.get(va, ("", 0, "", 0))
        rows.append((va, size, h.get("verdict", ""), h.get("class_hint", ""), b or "", n, why, cid, csz, cname))
    with open(os.path.join(HERE, "classfind.tsv"), "w") as f:
        f.write("va\tsize\tclassify_verdict\tclassify_hint\tclassfind\tvotes\tsignals\tcluster\tcluster_size\tcluster_class\n")
        for r in rows: f.write("%08X\t%d\t%s\t%s\t%s\t%d\t%s\t%s\t%d\t%s\n" % r)
    C = collections.Counter(); B = collections.Counter()
    for va, size, v, h, b, n, why, cid, csz, cname in rows:
        if not b and not h and cname: b = cname
        k = ("method, class unknown" if v == "method" and not h else ("hinted" if h else "free/unclear"))
        k2 = "assigned" if b else "not assigned"
        agree = " (agrees with hint)" if b and h and b == h else (" (differs from hint)" if b and h else "")
        C[(k, k2 + agree)] += 1; B[(k, k2 + agree)] += size
    for k in sorted(C): print("  %-24s %-34s %5d fns %9s B" % (k[0], k[1], C[k], format(B[k], ",")))
    print("wrote classfind.tsv")

if __name__ == "__main__":
    main()
