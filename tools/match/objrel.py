"""objrel.py: what a candidate instruction REALLY references, read from the relocations of the .obj the linker took it from.

The linked image only has addresses; two different symbols can lie the same distance from a third one in the candidate's compact
layout (review 2026-12-22: mcheck's sym-N fallback masked a store to the wrong global). The object file still says
"symbol + addend" for every address field, so a fallback can ask here before it trusts a coincidence.

  where(exe)                 {symbol: (va, obj basename)} from the .map next to exe
  reloc_at(exe, sym, off, n) [(symbol, addend)] of the relocations inside bytes [off, off+n) of function `sym`;
                             None when the object cannot be found or read (callers must then refuse, not guess)
"""
import os, re, struct

_MAP, _OBJ = {}, {}


def where(exe):
    key = os.path.abspath(exe)
    if key not in _MAP:
        out = {}
        try:
            with open(re.sub(r"\.exe$", ".map", key), errors="replace") as f:
                for line in f:
                    m = re.match(r"\s*\d+:[0-9a-f]+\s+(\S+)\s+([0-9a-f]{8})\s+(?:f\s+)?(?:i\s+)?(\S+\.obj)\s*$", line)
                    if m:
                        out.setdefault(m.group(1), (int(m.group(2), 16), m.group(3).split(":")[-1]))
        except OSError:
            pass
        _MAP[key] = out
    return _MAP[key]


def _find_obj(exe, base):
    d = os.path.dirname(os.path.abspath(exe))
    for p in (os.path.join(d, base), os.path.join(d, "obj", base), os.path.join(d, "..", "obj", base)):
        if os.path.exists(p):
            return os.path.normpath(p)
    return None


def _load(path):
    key = (path, os.path.getmtime(path))
    if key in _OBJ:
        return _OBJ[key]
    d = open(path, "rb").read()
    _, nsec, _, symptr, nsym, optsz, _ = struct.unpack_from("<HHIIIHH", d, 0)
    strtab = symptr + 18 * nsym

    def nm(raw):
        if raw[:4] == b"\0\0\0\0":
            o = strtab + struct.unpack_from("<I", raw, 4)[0]
            return d[o:d.index(b"\0", o)].decode("latin1")
        return raw.rstrip(b"\0").decode("latin1")
    syms, i = {}, 0
    while i < nsym:
        o = symptr + 18 * i
        val, sec, _, cls, naux = struct.unpack_from("<IhHBB", d, o + 8)
        syms[i] = (nm(d[o:o + 8]), val, sec, cls)
        i += 1 + naux
    secs = []
    for k in range(nsec):
        o = 20 + optsz + 40 * k
        size, rptr, relptr, _, nrel, _, _ = struct.unpack_from("<IIIIHHI", d, o + 16)
        rel = sorted(struct.unpack_from("<IIH", d, relptr + 10 * j) for j in range(nrel))
        secs.append((d[rptr:rptr + size] if rptr else b"", rel))
    defs = {}
    for name, val, sec, cls in syms.values():
        if sec > 0 and cls in (2, 3):
            defs.setdefault(name, (sec, val))
    _OBJ[key] = (syms, secs, defs)
    return _OBJ[key]


def reloc_at(exe, sym, off, n):
    return [(name, add) for _, name, add, _ in fields_at(exe, sym, off, n) or []]


def fields_at(exe, sym, off, n):
    """[(offset inside the instruction, symbol, addend, type)] ; type 6 = DIR32 (absolute), 0x14 = REL32 (call/jmp)"""
    import bisect
    w = where(exe).get(sym)
    path = w and _find_obj(exe, w[1])
    if not path:
        return None
    try:
        syms, secs, defs = _load(path)
    except (OSError, struct.error, ValueError):
        return None
    if sym not in defs:
        return None
    sec, val = defs[sym]
    raw, rel = secs[sec - 1]
    out = []
    i = bisect.bisect_left(rel, (val + off, 0, 0))
    while i < len(rel) and rel[i][0] < val + off + n:
        o, si, ty = rel[i]; i += 1
        if si in syms and o + 4 <= len(raw):
            out.append((o - val - off, syms[si][0], struct.unpack_from("<i", raw, o)[0], ty))
    return out
