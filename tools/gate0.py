#!/usr/bin/env python3
"""gate0.py: the asm/naked/_emit rule (LESSONS section 9), shared by try.py and build.py.

  gate0.py            check every src/*.cpp and include/** header; exit 1 on any problem
"""
import glob, os, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def gate0(path):
    """LESSONS section 9: __asm only inside a small inline/static helper called from C++;
    never _emit, naked, or asm in a target's own body. Returns a list of problems."""
    import re
    src = open(path, encoding="latin-1").read()
    # one pass over comments, string and char literals (a "//" inside a string is not a comment)
    code = re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'',
                  lambda m: re.sub(r"[^\n]", " ", m.group()) if m.group()[0] == "/" else m.group()[0] * 2,
                  src, flags=re.S)
    # maintainer 2026-12-22: only for functions listed in config/asm_functions.tsv (counted as assembly) the 30-line limit is waived;
    # the file says so with a line  // asm-functions: 005182F0 00518CF0
    waive = False; members = 0      # members: how many member functions of this file may hold asm themselves
    mk = re.findall(r"^// asm-functions:(.*)$", src, re.M)      # a joined file has several
    if mk:
        import fnindex
        lst = {va for va, k in fnindex.asm_functions().items() if k == "mixed"}; want = [int(x, 16) for x in " ".join(mk).split()]
        if want and all(v in lst for v in want):
            waive = True
            members = len({v for v in want if v in fnindex.asm_members()})
    bad = []
    if mk and not waive: bad.append("asm-functions marker names a function that is not 'mixed' in config/asm_functions.tsv")
    for pat, why in ((r"\b_+emit\b", "_emit (raw bytes)"), (r"\bnaked\b", "__declspec(naked)")):
        for m in re.finditer(pat, code):
            bad.append("line %d: %s" % (code.count("\n", 0, m.start()) + 1, why))
    # top-level blocks: header text before each depth-0 '{'
    depth, start, blocks, last = 0, 0, [], 0
    for i, ch in enumerate(code):
        if ch == "{":
            if depth == 0:
                start = i
                hdr = code[last:i]
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                blocks.append((start, i, hdr))
                last = i + 1
        elif ch == ";" and depth == 0:
            last = i + 1
    own = set()
    for m in re.finditer(r"\b_+asm\b", code):
        ln = code.count("\n", 0, m.start()) + 1
        blk = next((b for b in blocks if b[0] < m.start() < b[1]), None)
        if blk is None:
            bad.append("line %d: __asm outside a function" % ln)
            continue
        hdr = blk[2].strip().splitlines()[-1] if blk[2].strip() else ""
        nlines = code.count("\n", blk[0], blk[1])
        if re.search(r"\b(class|struct|union)\b", blk[2].split(";")[-1]):
            bad.append("line %d: __asm inside a class body (member function): a helper must be a free "
                       "inline/static function" % ln)
            continue
        if "::" in blk[2].split(";")[-1] and members:
            own.add(blk[0])
            if len(own) <= members: continue
        if re.search(r"\bvirtual\b|::", blk[2].split(";")[-1]):
            bad.append("line %d: __asm in a member/virtual function (%s): a helper must be a free "
                       "inline/static function" % (ln, hdr[:60]))
            continue
        if not re.search(r"\b(inline|static|__inline|__forceinline)\b", blk[2]):
            bad.append("line %d: __asm in a non-helper function (%s): only a small inline/static "
                       "helper may use asm" % (ln, hdr[:60]))
        elif nlines > 30 and not waive:
            bad.append("line %d: __asm helper is %d lines (limit 30)" % (ln, nlines))
    return sorted(set(bad))


def gate0_tree(path):
    """gate0 of a file and of every header it includes (try.py saw only the file, build.py also the headers: 2026-12-22)."""
    import re
    todo, seen, out = [os.path.abspath(path)], set(), []
    while todo:
        f = todo.pop()
        if f in seen: continue
        seen.add(f); b = gate0(f); out += b if len(seen) == 1 else [os.path.basename(f) + ": " + x for x in b]
        for m in re.finditer(r'^[ \t]*#[ \t]*include[ \t]*"([^"]+)"', open(f, encoding="latin-1").read(), re.M):
            for d in (os.path.dirname(f), os.path.dirname(os.path.abspath(path)), os.path.join(HERE, "include")):
                g = os.path.normpath(os.path.join(d, m.group(1).replace("\\", "/")))
                if os.path.exists(g): todo.append(g); break
    return out


def scan_all():
    fs = sorted((glob.glob(os.path.join(HERE, "src", "**", "*.cpp"), recursive=True) + glob.glob(os.path.join(HERE, "stubs", "*.cpp")))) + \
        sorted(glob.glob(os.path.join(HERE, "include", "**", "*.h"), recursive=True))
    out = []
    for f in fs:
        out += [f"{os.path.relpath(f, HERE)}: {b}" for b in gate0(f)]
    return out


if __name__ == "__main__":
    bad = scan_all()
    for b in bad:
        print("GATE0", b)
    sys.exit(1 if bad else 0)


# ---- review Dec 15 F14/F20: functions vs manifest rows, from the compiled objects (WARN only for now) ----
def _coff_funcs(path):
    """(name, storage class, comdat) for every function defined in a COFF object."""
    import struct
    d = open(path, "rb").read()
    nsec, _, so, ns, oh = struct.unpack_from("<HIIIH", d, 2)
    comdat = [bool(struct.unpack_from("<I", d, 20 + oh + 40 * k + 36)[0] & 0x1000) for k in range(nsec)]
    st, i, out = so + 18 * ns, 0, []
    while i < ns:
        raw = d[so + 18 * i:so + 18 * i + 18]
        v, sec, ty, cl, aux = struct.unpack_from("<IhHBB", raw, 8)
        if ty == 0x20 and sec > 0 and cl in (2, 3):
            o = struct.unpack_from("<I", raw, 4)[0]
            nm = raw[:8].rstrip(b"\0") if raw[:4] != b"\0" * 4 else d[st + o:d.index(b"\0", st + o)]
            out.append((nm.decode("latin-1"), cl, comdat[sec - 1]))
        i += 1 + aux
    return out


def row_warnings(objdir=None, manifest=None):
    import re
    objdir = objdir or os.path.join(HERE, 'build', 'obj'); manifest = manifest or os.path.join(HERE, 'config', 'manifest.tsv')
    cand, funcs = set(), set()
    for l in open(manifest, errors="replace"):
        c = l.rstrip("\n").split("\t")
        if len(c) > 4 and not l.startswith("#"):
            cand.add(c[4])
            if c[0] == "func": funcs.add(c[4])
    srcs = {os.path.splitext(os.path.basename(p))[0] for p in (glob.glob(os.path.join(HERE, "src", "**", "*.cpp"), recursive=True) + glob.glob(os.path.join(HERE, "stubs", "*.cpp")))}
    where, out = {}, []
    for o in sorted(glob.glob(os.path.join(objdir, "*.obj"))):
        stem = os.path.splitext(os.path.basename(o))[0]
        if stem not in srcs: continue
        try: fs = _coff_funcs(o)
        except Exception: continue
        for nm, cl, cd in fs:
            where.setdefault(nm, []).append((stem, cl, cd))
            gen = re.match(r"\?\?(_[GEDR]|[01])|\?(s|vf|v)[0-9A-Fa-f]{2,4}@", nm)   # compiler-made, vtable slot fillers
            if cl == 2 and nm not in cand and "stub" not in stem and not gen:   # (/Gy: every function is COMDAT, so that says nothing)
                out.append(f"ROWLESS {stem}.cpp defines {nm} (no manifest row: a dummy, or a helper that needs a row)")
    for nm in sorted(funcs):
        w = where.get(nm, [])
        if len(w) > 1 or any(cl == 3 for _, cl, cd in w):
            out.append(f"COPIES func row {nm}: defined as " + ", ".join(f"{s}{' static' if cl == 3 else ''}" for s, cl, cd in w))
    return out
