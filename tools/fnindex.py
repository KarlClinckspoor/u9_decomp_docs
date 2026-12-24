"""Our function index (config/functions.tsv) is the source of truth for the function list, sizes and
boundaries (maintainer, 2026-12-16). The Ghidra export (work/export/funcs.jsonl) is a hint only: names,
prototype, callers/callees and decompiled C. Use index_apply() on any export-derived record set."""
import os, csv
INDEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "functions.tsv")
SKIP = ("eh", "thunk", "fragment", "filler")
_cache = None

def load():
    """{va: dict(size, end, name, grouping)} for every row with a numeric size."""
    global _cache
    if _cache is None:
        _cache = {}
        with open(INDEX, newline="") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                s = r.get("size") or ""
                if s.isdigit():
                    _cache[int(r["address"], 16)] = dict(size=int(s), end=int(r["end"] or "0", 16),
                                                         name=r.get("name") or "", grouping=r.get("grouping") or "")
    return _cache

def size(va, default=None):
    r = load().get(va); return r["size"] if r else default

def is_function(va):
    """True if the index has va as a real function (not eh funclet / thunk / fragment)."""
    r = load().get(va); return bool(r) and r["grouping"] not in SKIP

def index_apply(recs, key="va", sizekey="size", keep_missing=False):
    """Filter/adjust a list of dict records: drop index fragments, take size from the index."""
    ix = load(); out = []
    for r in recs:
        va = r[key] if isinstance(r[key], int) else int(str(r[key]), 16)
        e = ix.get(va)
        if e is None:
            if keep_missing: out.append(r)
            continue
        if e["grouping"] in ("fragment", "filler"): continue
        if sizekey: r[sizekey] = e["size"] if isinstance(r.get(sizekey), int) or r.get(sizekey) is None else str(e["size"])
        out.append(r)
    return out


def asm_functions():
    """{va: 'mixed' | 'pure'}: functions counted as assembly by maintainer decision (config/asm_functions.tsv)."""
    p = os.path.join(os.path.dirname(INDEX), "asm_functions.tsv"); out = {}
    if os.path.exists(p):
        for l in open(p):
            c = l.rstrip("\n").split("\t")
            if len(c) > 1 and not l.startswith("#"): out[int(c[0], 16)] = c[1]
    return out


def asm_members():
    """listed functions whose inline asm sits in the member function itself (third column 'member')."""
    p = os.path.join(os.path.dirname(INDEX), "asm_functions.tsv")
    return {int(c[0], 16) for c in (l.rstrip("\n").split("\t") for l in open(p) if not l.startswith("#")) if len(c) > 2 and c[2] == "member"} if os.path.exists(p) else set()
