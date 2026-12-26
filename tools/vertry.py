#!/usr/bin/env python3
"""Fast trial of one function without linking: compile, take the function from the object, compare with the program.

  U9_VER=118 vertry.py src/x.cpp OLDADDR             one compile; prints the instructions that differ
  U9_VER=118 vertry.py src/x.cpp OLDADDR VARIANTS.py  the file sets V = [(label, [(old text, new text), ...]), ...];
                                                     prints the number of differing instructions of each, best first

VERBOSE=1: also the offsets of the differing lines.  U9_ROWS=file: more manifest rows, looked at first (functions not yet in the manifest).
Addresses and call targets are not compared (they are masked): try.py has the last word.
"""
import concurrent.futures as F, difflib, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capstone, objrel, ver, vc5
from mcheck import load_manifest, sections, va_to_off
ROOT = ver.ROOT

def main():
    src, addr = sys.argv[1], int(sys.argv[2], 16)
    row = next(r for r in (load_manifest(os.environ["U9_ROWS"]) if "U9_ROWS" in os.environ else []) + load_manifest(ver.MANIFEST) if r["kind"] == "func" and r["va"] == addr)
    d = open(ver.ORIG, "rb").read(); o = va_to_off(sections(ver.ORIG), addr); want = d[o:o + row["size"]]
    text = open(os.path.join(ROOT, src), encoding="latin1").read()
    V = [("as it is", [])]
    if len(sys.argv) > 3: ns = {}; exec(open(sys.argv[3]).read(), ns); V += ns["V"]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    A = re.compile(r"0x([4-9a-f][0-9a-f]{5}|1[0-3][0-9a-f]{5})\b")
    def dis(b, rel=()):
        b = bytearray(b)
        for k in rel:                                   # a relocation field gets a made-up address, so that both sides mask alike (fs:[0] stays)
            if k + 4 <= len(b) and b[max(0, k - 2):k - 1] != b"\x64" and b[max(0, k - 3):k - 2] != b"\x64": b[k:k + 4] = b"\0\0\x50\0"
        return [(i.address - 0x10000000, "call A" if i.mnemonic == "call" and i.op_str[:2] == "0x" else i.mnemonic if i.mnemonic[0] == "j" else A.sub("A", f"{i.mnemonic} {i.op_str}"))
                for i in md.disasm(bytes(b), 0x10000000)]
    def one(n, lab, reps):
        t = text
        for a, b in reps:
            if t.count(a) != 1: return lab, None, f"text occurs {t.count(a)} times: {a[:60]}"
            t = t.replace(a, b)
        w = ver.build("vt", f"{os.getpid()}_{n}"); os.makedirs(w, exist_ok=True)
        f = os.path.join(w, os.path.basename(src)); ob = f[:-4] + ".obj"
        open(f, "w", encoding="latin1").write(t)
        p = vc5.run(["wine", vc5.CL, "/c", "/nologo"] + vc5.flags_for(src) + ["/Iinclude", os.path.relpath(f, ROOT), "/Fo" + os.path.relpath(ob, ROOT)])
        try:
            if p.returncode or not os.path.exists(ob): return lab, None, (p.stdout + p.stderr).strip()[-600:]
            _, secs, defs = objrel._load(ob)
            s = next((x for x in (row["cand"], "_" + row["cand"]) if x in defs), None)
            if not s: return lab, None, "symbol not in the object: " + row["cand"]
            sn, v = defs[s]; code, rel = secs[sn - 1][0], secs[sn - 1][1]
            ks = [k - v for k in relocs(rel) if v <= k < v + len(want) + 64]
            b = code[v:v + len(want)]
            x, y = dis(want), dis(b, ks)
            lines = []
            for tag, i, j, k, l in difflib.SequenceMatcher(None, [q[1] for q in x], [q[1] for q in y], autojunk=False).get_opcodes():
                if tag != "equal": lines += [f"  {a:4x} - {c}" for a, c in x[i:j]] + [f"  {a:4x} + {c}" for a, c in y[k:l]]
            return lab, len(lines), "\n".join(lines)
        finally:
            for q in (f, ob):
                if os.path.exists(q): os.remove(q)
            os.rmdir(w)
    with F.ThreadPoolExecutor(int(os.environ.get("JOBS", "2"))) as ex:
        res = list(ex.map(lambda a: one(a[0], *a[1]), enumerate(V)))
    if len(V) == 1: print(res[0][1], "lines differ"); print(res[0][2][:6000]); return
    for lab, n, t in sorted(res, key=lambda r: (r[1] is None, r[1] or 0)): print(n if n is not None else "ERROR " + t[:200], lab, *(["@" + ",".join(sorted({l.split()[0] for l in t.splitlines()}))] if os.environ.get("VERBOSE") and n else []))

def relocs(rel):
    return [r[0] for r in rel] if not isinstance(rel, dict) else list(rel)
main()
