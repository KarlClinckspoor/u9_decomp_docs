#!/usr/bin/env python3
"""asmobj.py: the hand-written assembly of the software renderer (src/**/*.s) as objects for the link, and its comparison with u9.exe.

  asmobj.py build     assemble what changed to build/obj/*.obj (vc5.link does this itself); the object is the same for every version
  asmobj.py check     compare with the original program of U9_VER, byte by byte:
                      * code: all bytes outside address fields are the same (alignment between functions too)
                      * address fields: each name stands for ONE address in the whole assembly, two names never for the same one,
                        and a name shared with the C++ code for the address the manifest gives that C++ name
                      * the linked program build/<V>/candidate.exe, if there: same code, every field holds the address of its name
                      1.19f also writes build/asm_results.json (read by progress.py)

A line `# extern NAME CPPNAME` in a .s file gives a global the name it has in the C++ code (GNU as cannot write ? and @ in operands).
Needs i686-w64-mingw32-as and -objcopy (package binutils-mingw-w64-i686)."""
import collections, glob, hashlib, json, os, re, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ver
ROOT = ver.ROOT; PFX = "i686-w64-mingw32-"


def sources(): return sorted(glob.glob(os.path.join(ROOT, "src", "**", "*.s"), recursive=True))
def obj(src): return os.path.join(ROOT, "build", "obj", os.path.splitext(os.path.basename(src))[0] + "_asm.obj")


def build():
    """-> objects, up to date"""
    out = []
    for s in sources():
        o = obj(s); t = open(s, "rb").read(); key = hashlib.sha1(t).hexdigest(); k = o + ".key"; out.append(o)
        if os.path.exists(o) and os.path.exists(k) and open(k).read() == key: continue
        os.makedirs(os.path.dirname(o), exist_ok=True); tmp = f"{o}.{os.getpid()}"
        ren = re.findall(r"^# extern (\S+) (\S+)$", t.decode(), re.M)
        with open(tmp + ".ren", "w") as f: f.write("".join(f"{a} {b}\n" for a, b in ren))
        try:
            for c in ([PFX + "as", "-o", tmp, s], [PFX + "objcopy", "--redefine-syms=" + tmp + ".ren", tmp]):
                p = subprocess.run(c, capture_output=True, text=True)
                if p.returncode: raise SystemExit(f"{os.path.relpath(s, ROOT)}: {p.stderr[:2000]}")
            os.replace(tmp, o); open(k, "w").write(key)
        finally:
            for x in (tmp, tmp + ".ren"):
                if os.path.exists(x): os.remove(x)
    return out


def load(path):
    """COFF object -> [(section name, bytes, {offset: (symbol, relative?)})], {symbol: (section index or 0, value)}"""
    d = open(path, "rb").read(); _, ns, _, sp, n, oh, _ = struct.unpack_from("<HHIIIHH", d); st = sp + n * 18; names = {}; syms = {}; i = 0
    def nm(q): return (d[q:q + 8] if d[q:q + 4] != b"\0" * 4 else d[st + struct.unpack_from("<I", d, q + 4)[0]:].split(b"\0", 1)[0]).rstrip(b"\0").decode("latin1")
    while i < n:
        q = sp + 18 * i; v, s, _, c, aux = struct.unpack_from("<IhHBB", d, q + 8); names[i] = nm(q)
        if c in (2, 3) and not (c == 3 and aux): syms[names[i]] = (s, v)
        i += 1 + aux
    secs = []
    for k in range(ns):
        q = 20 + oh + 40 * k; name = d[q:q + 8].rstrip(b"\0").decode()
        if name[0] == "/": o = st + int(name[1:]); name = d[o:d.index(b"\0", o)].decode()
        size, raw, rel = struct.unpack_from("<III", d, q + 16); nr = struct.unpack_from("<H", d, q + 32)[0]; R = {}
        if struct.unpack_from("<I", d, q + 36)[0] & 0x01000000: nr = struct.unpack_from("<I", d, rel)[0] - 1; rel += 10    # more than 65,535
        for j in range(nr):
            a, s, ty = struct.unpack_from("<IIH", d, rel + 10 * j); R[a] = (names[s], ty == 0x14)
        secs.append((name, d[raw:raw + size] if raw else b"", R))
    return secs, syms


def pieces():
    """[(object, section number, name of the piece, bytes, relocations, {label: offset})]"""
    out = []
    for o in build():
        secs, syms = load(o)
        for k, (name, b, R) in enumerate(secs, 1):
            if not name.startswith(".text") or not b: continue
            L = {s: v for s, (n, v) in syms.items() if n == k and not s.startswith(".text")}
            out.append((o, k, min(L, key=lambda s: (L[s], "?" in s)), b.rstrip(b"\x90") if name != ".text" else b, R, L, secs, syms))
    return out


def target(w, b, r, s, secs, syms):
    """(name, address) that the field at r stands for; w: bytes of a program, b: of the object. GNU as writes the variables of the file itself
    as .bss + offset: the name is then the label at that offset."""
    v, a = struct.unpack_from("<I", w, r)[0], struct.unpack_from("<I", b, r)[0]
    if s != ".bss": return s, v - a & 0xffffffff
    k = next(i for i, x in enumerate(secs, 1) if x[0] == ".bss")
    return next((n for n, (c, o) in syms.items() if c == k and o == a), f".bss+{a:X}"), v


def same(a, b, R):
    """offset of the first byte outside the address fields that differs, or -1"""
    if a == b: return -1
    a, b = bytearray(a), bytearray(b)
    for r in R:
        if r + 4 <= len(a): a[r:r + 4] = b[r:r + 4] = b"\0\0\0\0"
    return -1 if a == b else next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))


def check():
    import fnindex, mcheck
    rows = mcheck.load_manifest(ver.MANIFEST); man = collections.defaultdict(set)
    for r in rows: man[r["cand"]].add(r["va"])
    S = mcheck.sections(ver.ORIG); tx = S[0]; text = mcheck.read_bytes(ver.ORIG, S, tx[2], min(tx[1], tx[3] if len(tx) > 4 else tx[1]))
    bad = []; at = {}; addr = {}; P = pieces(); fields = 0; total = 0
    for o, k, name, b, R, L, secs, syms in P:
        # where the piece lies: the C++ name of an entry point, else the only place with these bytes
        known = {v - off for s, off in L.items() for v in man.get(s, ()) if "?" in s}
        if len(known) > 1: bad.append(f"{name}: the manifest puts its entry points at different distances"); continue
        if known: va = known.pop()
        else:
            pat = b""; p = 0
            for r in sorted(R) + [len(b)]: pat += re.escape(b[p:r]) + (b"." * 4 if r < len(b) else b""); p = r + 4
            m = [x.start() for x in re.finditer(pat, text, re.S)]
            if len(m) != 1: bad.append(f"{name}: {len(m)} places with these bytes"); continue
            va = tx[2] + m[0]
        w = text[va - tx[2]:va - tx[2] + len(b)]; i = same(b, w, R); total += len(b)
        if i >= 0: bad.append(f"{name}: differs at {va + i:X}: {w[i:i + 8].hex()} vs {b[i:i + 8].hex()}"); continue
        at[name] = (va, len(b))
        for r, (s, rel) in R.items():
            s, v = target(w, b, r, s, secs, syms); fields += 1
            if addr.setdefault(s, v) != v: bad.append(f"{name}+{r:X}: {s} is {v:X} here and {addr[s]:X} before")
    for s, v in addr.items():
        if s in man and v not in man[s]: bad.append(f"{s}: {v:X}, the manifest says {', '.join('%X' % x for x in man[s])}")
        if "?" in s and s not in man: bad.append(f"{s}: no row in the manifest")
    for v, n in collections.Counter(addr.values()).items():
        if n > 1: bad.append(f"{v:X} has {n} names: " + ", ".join(s for s in addr if addr[s] == v))
    linked = ""
    exe = ver.build("candidate.exe"); mp = ver.build("candidate.map")
    if os.path.exists(exe) and "--nolink" not in sys.argv:
        M = {}
        for l in open(mp, errors="replace"):
            m = re.match(r"\s*[0-9a-f]{4}:[0-9a-f]{8}\s+(\S+)\s+([0-9a-f]{8})\s", l, re.I)
            if m: M[m[1]] = int(m[2], 16)
        C = mcheck.sections(exe); n = 0
        for o, k, name, b, R, L, secs, syms in P:
            if name not in M: bad.append(f"{name} is not in {os.path.relpath(mp, ROOT)}: build first"); continue
            w = mcheck.read_bytes(exe, C, M[name], len(b)); i = same(b, w, R)
            if i >= 0: bad.append(f"{name}: linked code differs at +{i:X}"); continue
            for r, (s, rel) in R.items():
                s, v = target(w, b, r, s, secs, syms); n += 1
                if s not in M: bad.append(f"{s} is not in the map")
                elif v != M[s]: bad.append(f"{name}+{r:X}: linked to {v:X}, {s} is {M[s]:X}")
        linked = f"; linked program: {n} address fields right"
    ok = not bad
    print(f"assembly {ver.V}: {len(at)}/{len(P)} pieces, {sum(n for _, n in at.values()):,} of {total:,} B identical, {fields:,} address fields, {len(addr)} globals{linked}" + ("" if ok else f"; {len(bad)} FAULTS"))
    for x in bad[:20]: print("  " + x)
    if ver.V == ver.BASE:
        A = sorted(at.values()); ix = fnindex.load(); good = [a for a, e in ix.items() if ok and any(v <= a and a + e["size"] <= v + n for v, n in A)]
        json.dump({"pass": sorted(good), "whole": ok}, open(os.path.join(ROOT, "build", "asm_results.json"), "w"))
    return 0 if ok else 1


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else "check"
    if c == "build": print("\n".join(os.path.relpath(o, ROOT) for o in build()))
    elif c == "check": sys.exit(check())
    else: sys.exit(__doc__)
