#!/usr/bin/env python3
"""Side-by-side, instruction-aligned diff of one function: original vs candidate.

Usage: diff.py <name|VA> [--exe candidate.exe] [--rows extra.tsv] [--all] [--plain]

  name   manifest orig_name (substring ok, e.g. 5dd6b0) or hex VA
  --exe  candidate image (default candidate.exe; try.py uses build/try/cand.exe)
  --all  print every line (default: differing lines with 2 lines of context)

Addresses are normalised before comparing: manifest symbols become NAME+off,
branch targets inside the function become L+off, other absolutes become
<abs> for anonymous .rdata constants; raw .data/.bss literals stay as written. So a line that differs
here is a real codegen difference, not linker placement.

Markers / score (0 = identical modulo linker placement; lower is closer):
  =  identical                             0
  r  same instruction, different registers 1
  m  same instruction, moved elsewhere     1  (reorder/scheduling)
  ~  same mnemonic, different operands     2
  x  different instruction                 3
  +  only in candidate / - only in orig    3
A score of 0 is necessary but not sufficient for PASS: mcheck.py is the
authority (it also verifies masked data values). Use this to steer.
"""
import os, re, sys, difflib, collections

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import mcheck  # noqa: E402

REGS = r"\b(e?[abcd]x|[abcd][lh]|e?[sd]i|e?[sb]p|[sd]il|st\(\d\))\b"
COST = {"=": 0, "r": 1, "m": 1, "~": 2, "x": 3, "+": 3, "-": 3}


class Image:
    """One side: exe + symbol resolver."""
    def __init__(self, exe, rows, cand):
        self.exe = exe
        self.secs = mcheck.sections(exe)
        self.rows = rows
        key = "cand_va" if cand else "va"
        self.res = mcheck.Resolver([(r[key], r["size"], i, r["kind"])
                                    for i, r in enumerate(rows) if key in r])

    def names_of(self, a):
        """Every symbol+offset reading of address a (inside, or one-past-end)."""
        out = []
        hit = self.res.resolve(a)
        if hit:
            out.append(hit)
        for va, size, idx, *_ in self.res.entries:
            if va <= a <= va + max(size, 1) and (idx, a - va) not in out:
                out.append((idx, a - va))
        if not out:
            hit = self.res.resolve_ext(a)
            if hit:
                out.append(hit)
        return [self.rows[i]["name"] + (f"+{o:#x}" if o else "") for i, o in out]

    def name_of(self, a, prefer=()):
        names = self.names_of(a)
        if not names:
            return None
        for n in names:
            if n in prefer:
                return n
        return names[0]


EXTRA_ROWS = []   # extra manifest files (try.py --rows), same TSV format


def load(exe):
    rows = mcheck.load_manifest(os.path.join(HERE, 'config', 'manifest.tsv'))
    for extra in EXTRA_ROWS:
        rows += mcheck.load_manifest(extra)
    syms = mcheck.parse_map(exe)
    miss = []
    for r in rows:
        try:
            n, v = mcheck.find_cand_sym(syms, r["cand"])
            r["cand_va"] = v
            r["cand_name"] = n          # mcheck.neg_key asks the object file by this name
        except SystemExit:
            miss.append(r)
    if miss:   # review F15: a missing function must not look like a clean diff
        print(f"diff.py: {len(miss)} row(s) have no candidate symbol and are not compared: "
              + ", ".join(f"{r['kind']} {r['name']}" for r in miss[:5]) + (" ..." if len(miss) > 5 else ""), file=sys.stderr)
    return rows


def find_row(rows, key):
    """Row for a name / VA / name substring. Prefers kind=func; errors on ambiguity."""
    def pick(hits, how):
        funcs = [r for r in hits if r["kind"] == "func"]
        if len(funcs) == 1:
            return funcs[0]
        if len(funcs) > 1:
            raise SystemExit(f"{key!r} ({how}) is ambiguous: " + ", ".join(h["name"] for h in funcs[:10]))
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise SystemExit(f"{key!r} ({how}) matches only non-func rows: "
                             + ", ".join(f"{h['kind']} {h['name']}" for h in hits[:10]))
        return None
    key_l = key.lower().replace("0x", "")
    r = pick([r for r in rows if r["name"] == key], "name")
    if r:
        return r
    try:
        r = pick([r for r in rows if r["va"] == int(key_l, 16)], "VA")
        if r:
            return r
    except ValueError:
        pass
    r = pick([r for r in rows if key_l in r["name"].lower() and r["kind"] == "func"], "name substring")
    if r:
        return r
    raise SystemExit(f"no manifest row matches {key!r}")


ADDR = re.compile(r"0x([0-9a-f]{5,8})\b")


def readings(ins, img):
    """Per line: set of every symbolic reading of every address on it."""
    out = []
    for _, _, text in ins:
        r = set()
        for m in ADDR.finditer(text):
            r.update(img.names_of(int(m.group(1), 16)))
        out.append(r)
    return out


def normalise(ins, start, size, img, other=None):
    """other[k]: readings of the OTHER side's line k. An address with several
    readings (one-past-end of A == start of B) takes one the other side shares."""
    out = []
    for k, (a, bs, text) in enumerate(ins):
        lp = other[k] if other and k < len(other) else set()
        t = re.sub(r"\s+", " ", text.split("#")[0]).strip()
        t = re.sub(r"<[^>]*>", "", t).strip()

        def sub(m):
            v = int(m.group(1), 16)
            if start <= v < start + size and re.match(r"(j\w+|call|loop\w*) ", t):
                return f"L+{v - start:#x}"
            names = img.names_of(v)
            if names:
                shared = sorted(n for n in names if n in lp)
                return shared[0] if shared else names[0]
            if v >= 0x77F000:
                return m.group(0)  # orig .data/.bss: raw-cast globals keep the same literal
            if v >= 0x400000:
                return "<abs>"     # anonymous .rdata constant; value checked by mcheck
            return m.group(0)
        t = ADDR.sub(sub, t)
        out.append(t)
    return out


USED = set()


def regless(t):
    return re.sub(REGS, "R", t)


def mnem(t):
    return t.split(" ")[0] if t else ""


def align(on, nn):
    """Return list of (tag, i_orig|None, j_cand|None)."""
    sm = difflib.SequenceMatcher(a=on, b=nn, autojunk=False)
    pairs = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            pairs += [("=", i1 + k, j1 + k) for k in range(i2 - i1)]
            continue
        a = list(range(i1, i2)); b = list(range(j1, j2))
        # inside a replace block pair up by register-insensitive equality first
        used_b = set()
        local = []
        for i in a:
            jj = next((j for j in b if j not in used_b and regless(on[i]) == regless(nn[j])), None)
            if jj is not None:
                used_b.add(jj); local.append(["r", i, jj])
            else:
                local.append(["-", i, None])
        rest_b = [j for j in b if j not in used_b]
        # remaining: pair positionally by same mnemonic, else as x
        for item in local:
            if item[0] == "-" and rest_b:
                j = rest_b.pop(0)
                item[0] = "~" if mnem(on[item[1]]) == mnem(nn[j]) else "x"
                item[2] = j
        for j in rest_b:
            local.append(["+", None, j])
        local.sort(key=lambda p: (p[1] if p[1] is not None else 1e9,
                                  p[2] if p[2] is not None else 1e9))
        pairs += [tuple(p) for p in local]
    # moved: an orig-only line whose text exists as a cand-only line elsewhere
    only_o = [k for k, p in enumerate(pairs) if p[0] == "-"]
    only_n = collections.defaultdict(list)
    for k, p in enumerate(pairs):
        if p[0] == "+":
            only_n[nn[p[2]]].append(k)
    drop = set()
    for k in only_o:
        t = on[pairs[k][1]]
        if only_n.get(t):
            kn = only_n[t].pop(0)
            pairs[k] = ("m", pairs[k][1], pairs[kn][2])
            drop.add(kn)
    return [p for k, p in enumerate(pairs) if k not in drop]


def diff_row(row, exe, rows=None):
    """Return (score, pairs, oins, nins, on, nn). Score None if unreadable."""
    rows = rows or load(exe)
    if "cand_va" not in row:
        raise SystemExit(f"{row['name']}: candidate symbol {row['cand']!r} not in {exe}.map")
    oimg = Image(mcheck.ORIG, rows, cand=False)
    nimg = Image(exe, rows, cand=True)
    oins = mcheck.disasm(mcheck.ORIG, row["va"], row["va"] + row["size"])
    nins = mcheck.disasm(exe, row["cand_va"], row["cand_va"] + row["size"])
    # trailing padding (int3/nop after the final ret) is not compiler output
    oins, nins = strip_pad(oins), strip_pad(nins)
    ro, rn = readings(oins, oimg), readings(nins, nimg)
    on = normalise(oins, row["va"], row["size"], oimg, other=rn)
    nn = normalise(nins, row["cand_va"], row["size"], nimg, other=ro)
    pairs = align(on, nn)
    score = sum(COST[p[0]] for p in pairs)
    return score, pairs, oins, nins, on, nn


def strip_pad(ins):
    last = max((k for k, (_, _, t) in enumerate(ins)
                if re.match(r"(ret|jmp)\b", t)), default=len(ins) - 1)
    tail = ins[last + 1:]
    if all(re.match(r"(nop|int3|\.byte|xchg ax,ax|lea esi,\[esi|\(bad\))", t) or not t
           for _, _, t in tail):
        return ins[:last + 1]
    return ins


def summary(pairs):
    c = collections.Counter(p[0] for p in pairs)
    return " ".join(f"{k}{c[k]}" for k in "rm~x+-" if c[k])


def render(row, score, pairs, oins, nins, on, nn, show_all=False, color=True):
    R = "\033[0m" if color else ""
    col = {"=": "", "r": "\033[33m", "m": "\033[36m", "~": "\033[35m", "x": "\033[31m",
           "+": "\033[32m", "-": "\033[31m"} if color else collections.defaultdict(str)
    keep = set(range(len(pairs)))
    if not show_all:
        keep = set()
        for k, p in enumerate(pairs):
            if p[0] != "=":
                keep.update(range(max(0, k - 2), min(len(pairs), k + 3)))
    lines = [f"{row['name']} @0x{row['va']:X} ({row['size']} B): "
             f"score {score}  [{summary(pairs) or 'identical'}]  "
             f"orig {len(oins)} insns / cand {len(nins)} insns",
             f"{'':2} {'ORIGINAL':<46} {'CANDIDATE'}"]
    last = -1
    for k, (tag, i, j) in enumerate(pairs):
        if k not in keep:
            continue
        if last >= 0 and k != last + 1:
            lines.append("   ...")
        last = k
        o = f"{oins[i][0] - row['va']:4x} {on[i]}" if i is not None else ""
        n = f"{nins[j][0] - row['cand_va']:4x} {nn[j]}" if j is not None else ""
        lines.append(f"{col[tag]}{tag} {o[:46]:<46} {n}{R}")
    return "\n".join(lines)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    exe = "build/candidate.exe"
    if "--rows" in sys.argv:
        rf = sys.argv[sys.argv.index("--rows") + 1]
        EXTRA_ROWS.append(os.path.abspath(rf))
        args = [a for a in args if a != rf]
    if "--exe" in sys.argv:
        exe = sys.argv[sys.argv.index("--exe") + 1]
        args = [a for a in args if a != exe]
    exe = os.path.join(HERE, exe) if not os.path.isabs(exe) else exe
    rows = load(exe)
    rc = 0
    for key in args:
        row = find_row(rows, key)
        if row["kind"] != "func":
            print(f"{row['name']}: kind {row['kind']} (diff.py compares functions)")
            continue
        score, *rest = diff_row(row, exe, rows)
        print(render(row, score, *rest, show_all="--all" in sys.argv,
                     color=sys.stdout.isatty() and "--plain" not in sys.argv))
        rc = rc or (1 if score else 0)
    return rc


if __name__ == "__main__":
    sys.exit(main())
