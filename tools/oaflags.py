"""oaflags.py: where /Oa applies (review Dec 15 F21). One table for area_prep and the c2trace sweeps.

RANGES come from the rules: 1 (UI library 0x5C5000-0x5D3C00), 152 (reaches 0x5D5630), 90 (Strm_5DEC20 0x5DE8E0..),
112 (stream 0x5E5390-0x5E5610). /Oa is not uniform even there (rule 112: 0x5C3700 gets worse), so outside the ranges
only a hint is given: near a function that already PASSes with /Oa (found from the promoted files' markers)."""
import glob, os, re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RANGES = [(0x5C5000, 0x5D5640, "UI library (rules 1, 152)"),
          (0x5DE8E0, 0x5E0000, "Strm_5DEC20 (rule 90)"),
          (0x5E5390, 0x5E5620, "stream (rule 112)")]
NEAR = 0x1000
_known = []


def in_range(a):
    return next((why for lo, hi, why in RANGES if lo <= a < hi), None)


def known():
    """VAs of func rows defined in a promoted src file whose vc5flags marker has /Oa (cached)."""
    if _known:
        return _known
    import gate0
    c2v = {}
    for l in open(os.path.join(HERE, 'config', 'manifest.tsv'), errors="replace"):
        c = l.rstrip("\n").split("\t")
        if len(c) > 4 and c[0] == "func":
            c2v[c[4]] = int(c[2], 16)
    for f in (glob.glob(os.path.join(HERE, "src", "**", "*.cpp"), recursive=True) + glob.glob(os.path.join(HERE, "stubs", "*.cpp"))):
        m = re.search(r"// vc5flags:([^\n]*)", "".join(open(f, errors="replace").readlines()[:5]))
        o = os.path.join(HERE, 'build', 'obj', os.path.basename(f)[:-4] + ".obj")
        if m and "/Oa" in m.group(1).split("   ")[0] and os.path.exists(o):
            _known.extend(c2v[n] for n, _, _ in gate0._coff_funcs(o) if n in c2v)
    _known.sort()
    return _known


def hint(a):
    """'use' inside a rule range, 'try' within NEAR of a known /Oa function, else None."""
    if in_range(a):
        return "use"
    return "try" if any(abs(a - k) < NEAR for k in known()) else None
