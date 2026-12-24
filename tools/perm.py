#!/usr/bin/env python3
"""Brute-force semantics-preserving source rewrites for ONE near-match function.

Usage: perm.py scratch/v.cpp <name|VA> --as src/x.cpp [options]
  e.g.  uv run python perm.py scratch/store_row_v2.cpp CombatMult_StoreRow \
            --as src/combat_mult.cpp --max 60

Options:
  --as src/x.cpp   try variants IN PLACE OF this src file (same as try.py).
                   Defaults to the source file itself when it lives in src/;
                   for a scratch COPY of a src file you must pass --as.
  --flags "..."    extra cl flags for every attempt (after per-file flags)
  --rows extra.tsv extra manifest rows (e.g. bss rows for named globals)
  --max N          attempt budget (default 60; ~2 s/attempt via try.py)
  --sweep-flags    also try the alias flags /Oa, /Ow, /Oa /Ow on the base source
  --no-combos      single-rule variants only (skip pairwise combinations)

Rewrite rules (mechanical, semantics-preserving; grounded in LESSONS §5):
  inc      X=X+1; <-> X++; <-> ++X; <-> X+=1;   (statement position only)
  cmp      a<b <-> b>a, a==b <-> b==a           (simple operands only)
  add      a+b <-> b+a                        (isolated +, simple operands)
  subs     p[i] <-> *(p+i)
  loop     for(A;B;C){…} <-> A;while(B){…C;}   (loop form controls tail merging)
  if       if(C) X else Y <-> if(!(C)) Y else X (branch polarity)
  decl     swap adjacent same-type declarations without initializers
  store    swap adjacent independent assignments (store-scheduling law)

Every attempt goes through try.py (incremental .try build, attempts.csv log,
mcheck authority). Stops at the first PASS. Otherwise reports the best score
and reprints its diff. Variants live in .perm/; the best is kept as .perm/best.cpp, a PASS
as .perm/pass.cpp. Exit 0 PASS, 1 no pass, 3 baseline does not compile/link (no search).
A PASS is byte-identity with the original, so semantics need no further review;
a FAIL only means the rewrite did not reproduce the original codegen.
"""
import os, sys, re, glob, shutil, hashlib, subprocess, itertools

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PERM = os.environ.get("U9_PERMDIR") or os.path.join(HERE, 'build', 'perm')   # own folder per parallel search

# complete numeric literals (float BEFORE int, so 0.0f is never split at "0")
NUM = r"(?:0[xX][0-9a-fA-F]+[uUlL]*|(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?[fFlL]?)"
SIMPLE = rf"(?:[A-Za-z_]\w*(?:\s*(?:\.|->)\s*\w+)*|{NUM})"
IDENT = r"[A-Za-z_]\w*"


def sha(text):
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def ws_skip(t, i):
    while i < len(t) and t[i] in " \t\r\n":
        i += 1
    return i


def balanced(t, i, open_c, close_c):
    """i points just after open_c; return index just after the matching close."""
    depth = 1
    while i < len(t) and depth:
        if t[i] == open_c:
            depth += 1
        elif t[i] == close_c:
            depth -= 1
        i += 1
    return i if depth == 0 else None


def split_top(s, sep):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == sep and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def parse_stmt(t, i):
    """Statement at i: '{…}' block or up to top-level ';'. Return (text, end)."""
    i = ws_skip(t, i)
    if i >= len(t):
        return None, None
    if t[i] == "{":
        j = balanced(t, i + 1, "{", "}")
        return (t[i:j], j) if j else (None, None)
    depth = 0
    j = i
    while j < len(t):
        ch = t[j]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == ";" and depth == 0:
            return t[i:j + 1], j + 1
        j += 1
    return None, None


# ---- rules: each fn(text) -> list of (sublabel, new_text) --------------------

def rule_inc(t):
    forms = [
        (rf"(^|[;{{}}])(\s*)({SIMPLE})\s*=\s*\3\s*\+\s*1\s*;",
         ["{p}{w}{x}++;", "{p}{w}++{x};", "{p}{w}{x} += 1;"], "inc:from-assign"),
        (rf"(^|[;{{}}])(\s*)({SIMPLE})\s*\+\+\s*;",
         ["{p}{w}{x} = {x} + 1;", "{p}{w}++{x};", "{p}{w}{x} += 1;"], "inc:from-post"),
        (rf"(^|[;{{}}])(\s*)\+\+\s*({SIMPLE})\s*;",
         ["{p}{w}{x}++;", "{p}{w}{x} = {x} + 1;"], "inc:from-pre"),
        (rf"(^|[;{{}}])(\s*)({SIMPLE})\s*\+=\s*1\s*;",
         ["{p}{w}{x}++;"], "inc:from-addassign"),
        (rf"(^|[;{{}}])(\s*)({SIMPLE})\s*=\s*\3\s*-\s*1\s*;",
         ["{p}{w}{x}--;", "{p}{w}--{x};", "{p}{w}{x} -= 1;"], "dec:from-assign"),
        (rf"(^|[;{{}}])(\s*)({SIMPLE})\s*--\s*;",
         ["{p}{w}{x} = {x} - 1;", "{p}{w}--{x};"], "dec:from-post"),
    ]
    out = []
    for pat, alts, label in forms:
        rx = re.compile(pat, re.M)
        if not rx.search(t):
            continue
        for k, alt in enumerate(alts):
            def sub(m, alt=alt):
                return alt.format(p=m.group(1), w=m.group(2), x=m.group(3))
            nt = rx.sub(sub, t)
            if nt != t:
                out.append((f"{label}[{k}]", nt))
    return out


def rule_cmp(t):
    mirror = {"<": ">", ">": "<", "<=": ">=", ">=": "<=", "==": "==", "!=": "!="}
    rx = re.compile(rf"({SIMPLE})\s*(<=|>=|==|!=|<|>)\s*({SIMPLE})")
    def sub(m):
        return f"{m.group(3)} {mirror[m.group(2)]} {m.group(1)}"
    nt = rx.sub(sub, t)
    return [("cmp:swap", nt)] if nt != t else []


def rule_add(t):
    rx = re.compile(rf"({SIMPLE})\s*\+\s*({SIMPLE})")
    out, last = [], 0
    changed = False
    for m in rx.finditer(t):
        if m.start() < last:
            continue
        a, b = m.group(1), m.group(2)
        before = t[:m.start()].rstrip()
        after = t[m.end():].lstrip()
        # isolated addition only: no +/- chain, no ++/-- adjacency
        if before and before[-1] in "+-":
            continue
        if after and after[0] in "+-=":
            continue
        out.append(t[last:m.start()]); out.append(f"{b} + {a}")
        last = m.end()
        changed = True
    if not changed:
        return []
    out.append(t[last:])
    return [("add:swap", "".join(out))]


def rule_subs(t):
    out = []
    rx1 = re.compile(rf"\b({SIMPLE})\s*\[\s*({SIMPLE})\s*\]")
    nt = rx1.sub(r"*(\1 + \2)", t)
    if nt != t:
        out.append(("subs:deref", nt))
    rx2 = re.compile(rf"\*\s*\(\s*({SIMPLE})\s*\+\s*({SIMPLE})\s*\)")
    nt = rx2.sub(r"\1[\2]", t)
    if nt != t:
        out.append(("subs:index", nt))
    return out


def rule_loop(t):
    out = []
    # for -> while
    pieces, last, changed = [], 0, False
    for m in re.finditer(r"\bfor\s*\(", t):
        e = balanced(t, m.end(), "(", ")")
        if not e:
            continue
        parts = split_top(t[m.end():e - 1], ";")
        if len(parts) != 3:
            continue
        body, bend = parse_stmt(t, e)
        if body is None:
            continue
        init, cond, step = (p.strip() for p in parts)
        inner = body[1:-1].strip() if body.startswith("{") else body
        new = (init + "; " if init else "") + f"while ({cond}) {{ {inner} {step}; }}"
        pieces.append(t[last:m.start()]); pieces.append(new)
        last = bend
        changed = True
    if changed:
        pieces.append(t[last:])
        out.append(("loop:for->while", "".join(pieces)))
    # while -> for (simple init assignment + trailing simple step statement)
    rx = re.compile(rf"({IDENT}\s*=\s*[^;{{}}]+;)\s*while\s*\(([^()]*)\)\s*\{{")
    pieces, last, changed = [], 0, False
    for m in rx.finditer(t):
        e = balanced(t, m.end(), "{", "}")
        if not e:
            continue
        body = t[m.end():e - 1]
        stmts = split_top(body, ";")
        if len(stmts) < 2:
            continue
        step = stmts[-2].strip()   # last element is the empty tail after final ';'
        if not step or not re.fullmatch(rf"{SIMPLE}\s*(\+\+|--|\+=\s*1|-=\s*1|=\s*[^;]+)", step):
            continue
        newbody = ";".join(stmts[:-2]).strip()
        init = m.group(1).strip()[:-1].strip()
        new = f"for ({init}; {m.group(2).strip()}; {step}) {{ {newbody}; }}"
        pieces.append(t[last:m.start()]); pieces.append(new)
        last = e
        changed = True
    if changed:
        pieces.append(t[last:])
        out.append(("loop:while->for", "".join(pieces)))
    return out


def rule_if(t):
    pieces, last, changed = [], 0, False
    for m in re.finditer(r"\bif\s*\(", t):
        e = balanced(t, m.end(), "(", ")")
        if not e:
            continue
        cond = t[m.end():e - 1].strip()
        then, tend = parse_stmt(t, e)
        if then is None:
            continue
        k = ws_skip(t, tend)
        if not t.startswith("else", k):
            continue
        els, eend = parse_stmt(t, k + 4)
        if els is None or els.lstrip().startswith("if"):
            continue   # leave else-if chains alone
        new = f"if (!({cond})) {els} else {then}"
        pieces.append(t[last:m.start()]); pieces.append(new)
        last = eend
        changed = True
    if not changed:
        return []
    pieces.append(t[last:])
    return [("if:invert", "".join(pieces))]


def rule_decl(t):
    rx = re.compile(rf"(?m)^([ \t]*)([A-Za-z_]\w*[ \t]+)({IDENT})[ \t]*;[ \t]*\n"
                    rf"\1\2({IDENT})[ \t]*;")
    def sub(m):
        return f"{m.group(1)}{m.group(2)}{m.group(4)};\n{m.group(1)}{m.group(2)}{m.group(3)};"
    nt = rx.sub(sub, t)
    return [("decl:swap", nt)] if nt != t else []


def rule_store(t):
    rx = re.compile(rf"(?m)^([ \t]*)({SIMPLE})[ \t]*=[ \t]*([^;()]+);[ \t]*\n"
                    rf"\1({SIMPLE})[ \t]*=[ \t]*([^;()]+);")
    def sub(m):
        a, ra, b, rb = m.group(2), m.group(3), m.group(4), m.group(5)
        if a == b:
            return m.group(0)
        if re.search(rf"\b{re.escape(b)}\b", ra) or re.search(rf"\b{re.escape(a)}\b", rb):
            return m.group(0)
        return f"{m.group(1)}{b} = {rb};\n{m.group(1)}{a} = {ra};"
    nt = rx.sub(sub, t)
    return [("store:swap", nt)] if nt != t else []


RULES = [("inc", rule_inc), ("cmp", rule_cmp), ("add", rule_add), ("subs", rule_subs),
         ("loop", rule_loop), ("if", rule_if), ("decl", rule_decl), ("store", rule_store)]


# ---- driver -----------------------------------------------------------------

def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name)
        v = sys.argv[i + 1]
        del sys.argv[i:i + 2]
        return v
    return default


def run_try(path, name, as_src, flags, rows, note, quiet=True):
    cmd = [sys.executable, os.path.join(HERE, "tools", "try.py"), path, name, "--note", note]
    if quiet:
        cmd += ["--quiet", "--no-equiv"]      # only the score is used; equiv costs ~19 s per FAIL
    if as_src:
        cmd += ["--as", as_src]
    if flags:
        cmd += ["--flags", flags]
    if rows:
        cmd += ["--rows", rows]
    p = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, timeout=300)
    out = p.stdout + p.stderr
    if "COMPILE FAIL" in out or "LINK FAIL" in out:
        return "COMPILE_FAIL", None, out
    m = re.search(r"^(PASS|FAIL)\s+\S+\s+\(\d+ B\) score (\S+)", out, re.M)
    if not m:
        return "ERROR", None, out
    score = None if m.group(2) == "None" else int(m.group(2))
    return m.group(1), score, out


def main():
    as_src = opt("--as")
    flags = opt("--flags", "")
    rows = opt("--rows")
    max_n = int(opt("--max", "60"))
    sweep = "--sweep-flags" in sys.argv
    combos = "--no-combos" not in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__)
        return 2
    src, name = args[0], args[1]
    if not os.path.exists(src):
        raise SystemExit(f"no such file: {src}")
    # a perm starting from a src/ file replaces that TU; without --as the copy
    # would link ALONGSIDE it and collide (LNK2005)
    if not as_src and os.path.abspath(src) in {
            os.path.abspath(p) for p in (glob.glob(os.path.join(HERE, "src", "**", "*.cpp"), recursive=True) + glob.glob(os.path.join(HERE, "stubs", "*.cpp")))}:
        as_src = os.path.abspath(src)
    os.makedirs(PERM, exist_ok=True)
    base = open(src).read()
    seen = {sha(base)}
    results = []          # (label, result, score, path)
    best = [None, None, None]   # score, path, label
    n = 0

    def attempt(label, text, fl):
        nonlocal n
        h = sha(text + "|" + fl)
        if h in seen:
            return None
        seen.add(h)
        n += 1
        path = os.path.join(PERM, f"v{n:03d}.cpp")
        with open(path, "w") as f:
            f.write(text)
        res, score, out = run_try(path, name, as_src, fl, rows, f"perm: {label}")
        results.append((label, res, score, path))
        if res == "PASS":
            shutil.copy(path, os.path.join(PERM, "pass.cpp"))
            print(f"[{n}/{max_n}] {label}: PASS -> .perm/pass.cpp")
            return "PASS"
        if score is not None and (best[0] is None or score < best[0]):
            best[:] = [score, path, label]
        tag = f"score {score}" if score is not None else res
        imp = ""
        if score is not None and results and results[0][2] is not None and score < results[0][2]:
            imp = f" (base {results[0][2]})"
        print(f"[{n}/{max_n}] {label}: {tag}{imp}")
        if res == "ERROR":
            print(out.strip()[:400])
        return res

    def finish(code):
        print(f"\n{len(results)} attempts: "
              f"{sum(1 for r in results if r[1] == 'PASS')} pass, "
              f"{sum(1 for r in results if r[1] == 'FAIL')} fail, "
              f"{sum(1 for r in results if r[1] == 'COMPILE_FAIL')} compile-fail")
        ranked = sorted((r for r in results if r[2] is not None), key=lambda r: r[2])
        for label, res, score, path in ranked[:10]:
            print(f"  score {score:<4} {res:<5} {label}  ({os.path.relpath(path, HERE)})")
        if best[1]:
            shutil.copy(best[1], os.path.join(PERM, "best.cpp"))
            print(f"\nbest: {best[2]} (score {best[0]}) -> .perm/best.cpp; diff:")
            _, _, out = run_try(best[1], name, as_src, flags, rows,
                                "perm: best (diff reprint)", quiet=False)
            print(out.strip())
        return code

    # baseline
    res = attempt("base", base, flags)
    if res == "PASS":
        print("base already PASSes; nothing to search")
        return 0
    if res is None:
        raise SystemExit("baseline produced no result")
    if res in ("COMPILE_FAIL", "ERROR"):      # every variant would fail the same way: spend no budget
        print("baseline does not compile/link/check; no search")
        return 3

    queue = []
    if sweep:
        for fl in ("/Oa", "/Ow", "/Oa /Ow"):
            queue.append((f"flags:{fl}", base, (flags + " " + fl).strip()))
    canonical = {}
    for rname, fn in RULES:
        for label, text in fn(base):
            if sha(text + "|" + flags) not in seen:
                queue.append((f"{rname}:{label}", text, flags))
                canonical.setdefault(rname, (label, text))

    while queue and n < max_n:
        label, text, fl = queue.pop(0)
        if attempt(label, text, fl) == "PASS":
            return finish(0)

    if combos and n < max_n and canonical:
        # pairwise composition, best-improving rules first
        order = sorted(canonical,
                       key=lambda rn: next((r[2] for r in results
                                            if r[0].startswith(rn + ":") and r[2] is not None),
                                           10**9))
        for ra, rb in itertools.combinations(order, 2):
            if n >= max_n:
                break
            t = canonical[ra][1]
            v = dict(RULES)[rb](t)
            if not v:
                continue
            label = f"{ra}+{rb}"
            if attempt(label, v[0][1], flags) == "PASS":
                return finish(0)
    return finish(1)


if __name__ == "__main__":
    sys.exit(main())
