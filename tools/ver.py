"""ver.py: which version of u9.exe is built and compared. Chosen by the environment variable U9_VER (`make build V=118`), default 119.

  V          '119', '118', '107', ...; '118jp' = the Japanese 1.18 (U9_VER 118 and U9_JP)
  ORIG       the original program of that version
  MANIFEST, INDEX    config/ for 119, config/versions/<V>/ for the others (manifest made by vermanifest.py)
  build(*p)  path under build/ for 119, build/<V>/ for the others
  flags(src) ['/DU9_VER=<V>'] when the file or one of its headers mentions U9_VER, else []. Files that do not mention it give the
             same object in every version, so all versions share the one in build/obj.
"""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = os.environ.get("U9_VER") or "119"
BASE = "119"
_U = os.path.join(ROOT, "..", "u9_versions")
ORIGS = {"119": os.path.join(ROOT, "u9.exe"), "118": os.path.join(_U, "u9_v118_clean.exe"),
         "107": os.path.join(_U, "u9_v107_clean.exe"), "105": os.path.join(_U, "u9_v105_clean.exe"),
         "103": os.path.join(_U, "u9_v103_clean.exe"), "118jp": os.path.join(_U, "u9_v118jp.exe")}
if V not in ORIGS:
    raise SystemExit(f"U9_VER={V}: known versions are {', '.join(ORIGS)}")
DEFS = {"118jp": ["/DU9_VER=118", "/DU9_JP"]}.get(V, [f"/DU9_VER={V}"])            # the Japanese program is a 1.18 with changes of its own
ORIG = os.path.normpath(ORIGS[V])
CONFIG = os.path.join(ROOT, "config") if V == BASE else os.path.join(ROOT, "config", "versions", V)
MANIFEST, INDEX = os.path.join(CONFIG, "manifest.tsv"), os.path.join(CONFIG, "functions.tsv")


def build(*p):
    return os.path.join(ROOT, "build", *(() if V == BASE else (V,)), *p)


_DEP = {}


def depends(src):
    """does src, or a header it includes, mention U9_VER or U9_JP? (a header that cannot be resolved: assume yes)"""
    import vc5
    src = os.path.abspath(os.path.join(ROOT, src))
    if src not in _DEP:
        d = vc5.deps_of(src)
        _DEP[src] = d is None or any(_mentions(p) for p in [src, *d])
    return _DEP[src]


_M = {}


def _mentions(p):
    if p not in _M:
        with open(p, "rb") as f:
            t = f.read()
            _M[p] = b"U9_VER" in t or b"U9_JP" in t
    return _M[p]


def flags(src):
    return DEFS if depends(src) else []


def obj(src):
    """object of a source file: build/<V>/obj for files that depend on the version, else the shared build/obj"""
    o = os.path.splitext(os.path.basename(src))[0] + ".obj"
    return build("obj", o) if depends(src) else os.path.join(ROOT, "build", "obj", o)
