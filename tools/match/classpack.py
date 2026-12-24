"""classpack.py: group the remaining open C++ functions into per-class work packs (no workers launched).

Class of each open function, best source first:
  certain   vtable slot of one class / ctor / dtor (index/classes.tsv; shared slots -> common base)
  find      classfind.py vote (this-flow; 96 % precision on certain methods)
  hint      classify_free.py class hint
  cluster   classfind.py cluster that contains named members
  anon      classfind.py cluster without a name -> one unnamed class (Anon_<first VA>)
  region    nothing else: grouped with its address neighbours in the same tu_map region (Region_<start>)
Behaviour-matched (EQUIV) functions are left out (accepted for now).

Pack rules: one class per pack; small classes (< SMALL bytes) are joined with their parent/child class pack when the
sum stays under LIMIT; big classes are split at tu_map region boundaries, then into address-ordered chunks of
<= LIMIT bytes / MAXN functions.
For each pack: methods (va, size, class source), header(s), parent chain headers, vtable, matched sibling files.

  classpack.py            write model_eval/class_packs.tsv and model_eval/work/packs/<pack>.md; print a summary
"""
import os, sys, re, csv, json, collections, bisect, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import progress as P, fnindex
LIMIT, MAXN, SMALL = 9000, 14, 1500
ME = os.path.join(HERE, "..", "model_eval"); OUT = os.path.join(ME, "work", "packs")

def load():
    res = json.load(open(os.path.join(HERE, "results.json"))); passed = set(res["pass_list"])
    by = {r["va"]: r for r in P.load_manifest() if r["kind"] == "func"}
    ix = fnindex.load()
    skip = {va for va, e in ix.items() if e["grouping"] in ("dead", "unindexed")}
    eq = set()
    for l in open(os.path.join(ME, "equiv_open.tsv")):
        x = l.split("\t")
        if len(x) > 5 and x[5] == "EQUIV": eq.add(int(x[0], 16))
    if os.environ.get("WITH_EQUIV"): eq = set()     # another try at the behaviour-match functions (maintainer 2026-12-23)
    GIANTS = {0x5F5CB0, 0x60CBE0}                  # effect system: separate generator project (targets_effects.md)
    open_ = [(va, s) for va, s, _ in P.load_functions() if va < P.CRT_START and va not in GIANTS and not (P.ASM_RANGE[0] <= va < P.ASM_RANGE[1])
             and va not in skip and va not in eq and not (by.get(va) and by[va]["name"] in passed)]
    return open_, by, passed

def main():
    import classfind as CF                      # certain classes, parents
    open_, by, passed = load()
    cf = {int(r["va"], 16): r for r in csv.DictReader(open(os.path.join(HERE, "classfind.tsv")), delimiter="\t")}
    sw = {int(r["va"], 16): r for r in csv.DictReader(open(os.path.join(HERE, "classsweep.tsv")), delimiter="\t")}   # 2026-12-21
    vt = {}
    for r in csv.DictReader(open(os.path.join(HERE, "..", "index", "classes.tsv")), delimiter="\t", quoting=csv.QUOTE_NONE):
        vt[r["class"]] = r["vtable"]
    tu = sorted(tuple(int(x, 16) for x in l.split("\t")[:2]) for l in open(os.path.join(HERE, "tu_map.tsv")) if re.match(r"[0-9A-F]{8}\t", l))
    ts = [a for a, _ in tu]
    def region(va):
        k = bisect.bisect_right(ts, va) - 1
        return tu[k][0] if k >= 0 and va < tu[k][1] else (va & ~0xFFF)
    cls = {}; src = {}
    for va, s in open_:
        r = cf.get(va, {}); w = sw.get(va, {})
        if va in CF.CLS: c, k = CF.CLS[va], "certain"
        elif w.get("class"): c, k = w["class"], ("certain" if w["evidence"] == "sym" else "infile" if w["kind"] == "infile" else "sweep%.0f" % (100 * float(w["precision"])))
        elif w.get("kind") == "free": c, k = "Region_%X" % region(va), "free"
        elif int(r.get("cluster_size") or 0) > 1: c, k = "Anon_" + r["cluster"], "anon"
        else: c, k = "Region_%X" % region(va), "region"
        cls[va] = c; src[va] = k
    # headers: include/**.h defining struct/class X
    hdr = collections.defaultdict(list)
    for h in glob.glob(os.path.join(HERE, "include", "**", "*.h"), recursive=True):
        try: t = open(h, errors="replace").read()
        except OSError: continue
        for m in re.finditer(r"\b(?:struct|class)\s+(\w+)\s*(?::[^{;]*)?\{", t): hdr[m.group(1)].append(os.path.relpath(h, os.path.join(HERE, "include")))
    # matched sibling files: src files that define methods of the class
    sib = collections.defaultdict(collections.Counter)
    for f in glob.glob(os.path.join(HERE, "src", "*.cpp")):
        t = open(f, errors="replace").read()
        for m in re.finditer(r"\b(\w+)::\w+\s*\(", t): sib[m.group(1)][os.path.basename(f)] += 1
    groups = collections.defaultdict(list)
    for va, s in open_: groups[cls[va]].append((va, s))
    # join small classes with a parent/child pack
    parent = CF.parent; size = {c: sum(s for _, s in L) for c, L in groups.items()}
    joined = {}
    for c in sorted(groups, key=lambda c: size[c]):
        if size[c] >= SMALL or c.startswith(("Region_", "Anon_")): continue
        rel = [p for p in [parent.get(c, "")] + [k for k, v in parent.items() if v == c] if p in groups and p != c]
        for p in rel:
            root = joined.get(p, p)
            if size[root] + size[c] <= LIMIT and len(groups[root]) + len(groups[c]) <= MAXN:
                groups[root] += groups.pop(c); size[root] += size[c]; joined[c] = root; break
    packs = []
    for c, L in groups.items():
        L.sort(); cur = []; cb = 0; creg = None
        for va, s in L:
            rg = region(va)
            if cur and (cb + s > LIMIT or len(cur) >= MAXN or (rg != creg and cb >= SMALL)):
                packs.append((c, cur)); cur = []; cb = 0
            cur.append((va, s)); cb += s; creg = rg
        if cur: packs.append((c, cur))
    os.makedirs(OUT, exist_ok=True)
    for f in glob.glob(os.path.join(OUT, "*.md")): os.remove(f)
    rows = []; n_by = collections.Counter()
    for k, (c, L) in enumerate(sorted(packs, key=lambda p: (-sum(s for _, s in p[1]), p[0]))):
        pid = "P%03d" % (k + 1); b = sum(s for _, s in L)
        classes = sorted({cls[va] for va, _ in L})
        heads = sorted({h for x in classes for h in hdr.get(x, [])})
        chain = []
        for x in classes:
            y = parent.get(x, "")
            while y and y not in chain and len(chain) < 8: chain.append(y); y = parent.get(y, "")
        sibs = sorted({f for x in classes for f, _ in sib.get(x, collections.Counter()).most_common(3)})
        kinds = collections.Counter(src[va] for va, _ in L)
        kind = "region" if c.startswith("Region_") else ("anon" if c.startswith("Anon_") else "class")
        n_by[kind] += 1
        rows.append((pid, kind, ",".join(classes), len(L), b, ",".join("%s=%d" % kv for kv in kinds.most_common()),
                     "yes" if heads else "no", ",".join(chain), len(sibs)))
        md = ["# %s: %s (%d functions, %d B)" % (pid, ", ".join(classes), len(L), b), "",
              "Class source per function: certain = vtable/ctor/dtor or an existing symbol; sweepNN = two or more static clues, NN % right in",
              "validation; infile = in this class's file, maybe not a member; anon = unnamed `this` cluster; free = free function;",
              "region = address neighbours only.", "",
              "| VA | size | class | source |", "|---|---:|---|---|"]
        md += ["| %06X | %d | %s | %s |" % (va, s, cls[va], src[va]) for va, s in L]
        md += ["", "Headers: " + (", ".join("include/" + h for h in heads) if heads else "none yet (write include/cls/<Class>.h)"),
               "Parent chain: " + (" -> ".join(chain) if chain else "-"),
               "Vtables: " + (", ".join("%s @ %s" % (x, vt[x]) for x in classes if vt.get(x)) or "-"),
               "Matched sibling sources (examples): " + (", ".join("src/" + f for f in sibs) if sibs else "-")]
        open(os.path.join(OUT, pid + ".md"), "w").write("\n".join(md) + "\n")
    # bundles: whole small packs joined in address order (same or next tu region) up to one worker's size
    first = {}
    for (c, L), r in zip(sorted(packs, key=lambda p: (-sum(s for _, s in p[1]), p[0])), rows): first[r[0]] = L[0][0]
    bundle = {}; nb = 0; cur = []; cb = cn = 0; last_rg = None
    for r in sorted(rows, key=lambda r: first[r[0]]):
        if r[4] > 2048:
            nb += 1; bundle[r[0]] = "B%03d" % nb; continue
        rg = region(first[r[0]])
        if cur and (cb + r[4] > LIMIT or cn + r[3] > MAXN or (last_rg is not None and abs(rg - last_rg) > 0x20000)):
            cur = []; cb = cn = 0
        if not cur: nb += 1
        cur.append(r[0]); cb += r[4]; cn += r[3]; last_rg = rg; bundle[r[0]] = "B%03d" % nb
    with open(os.path.join(ME, "class_packs.tsv"), "w") as f:
        f.write("pack\tbundle\tkind\tclasses\tfunctions\tbytes\tclass_sources\theader\tparents\tsibling_files\n")
        for r in rows: f.write("\t".join(str(x) for x in (r[0], bundle[r[0]]) + r[1:]) + "\n")
    bb = collections.Counter(); bn = collections.Counter()
    for r in rows: bb[bundle[r[0]]] += r[4]; bn[bundle[r[0]]] += r[3]
    print("%d worker bundles (whole packs; small packs joined by address): sizes %s" % (len(bb), dict(collections.Counter(
        "<=2 KB" if v <= 2048 else "2-5 KB" if v <= 5120 else "5-9 KB" if v <= LIMIT else ">9 KB" for v in bb.values()))))
    tb = collections.Counter(); tn = collections.Counter()
    for r in rows: tb[r[1]] += r[4]; tn[r[1]] += r[3]
    print("%d packs from %d open functions (%s B)" % (len(rows), len(open_), format(sum(s for _, s in open_), ",")))
    for k in ("class", "anon", "region"):
        print("  %-7s %4d packs %5d functions %10s B" % (k, n_by[k], tn[k], format(tb[k], ",")))
    hb = sum(r[4] for r in rows if r[1] == "class" and r[6] == "yes")
    print("  class packs with a header already: %d (%s B)" % (sum(1 for r in rows if r[1] == "class" and r[6] == "yes"), format(hb, ",")))
    sz = collections.Counter(("<=2 KB" if r[4] <= 2048 else "2-5 KB" if r[4] <= 5120 else "5-9 KB" if r[4] <= LIMIT else ">9 KB (one big function)") for r in rows)
    print("  pack sizes:", dict(sz))
    print("wrote model_eval/class_packs.tsv and model_eval/work/packs/*.md")

if __name__ == "__main__":
    main()
