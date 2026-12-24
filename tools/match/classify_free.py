#!/usr/bin/env python3
"""classify_free.py [--out free_class.tsv] : do the game functions Ghidra left without a class look like methods?

Static signals from the ORIGINAL bytes (capstone) and the Ghidra export (callers):
  ecx_in   ecx is read before it is written (a `push ecx` is ignored: VC5 uses it to make a 4-byte frame slot)
  edx_in   edx is read before it is written (with ecx_in: a __fastcall with two register arguments)
  ret_n    `ret N` (callee pops: thiscall/stdcall/fastcall) vs plain `ret`
  site_ecx share of call sites (in callers) whose last few instructions before the call write ecx and not edx
  vslot    the address sits in a vtable: Ghidra's (work/export/classes_live.tsv) or a run of >= 2 code pointers in .rdata
  vstore   the function stores a .rdata address into [reg] (a constructor/destructor setting the vptr)
Verdict: method (+ class when vslot/vstore name one, or the callers' class when they pass their own this),
fastcall-free, free, or unclear. Scored first on byte-matched functions, whose mangled symbol says whether they are
members (?x@Cls@@[ABEFIJMNQRUV]... or ??0/??1) or free (@@Y / @@Z), so the precision is measured, not guessed.
"""
import collections, json, os, re, struct, sys
import capstone
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mcheck, progress as P

EXP = os.path.join(HERE, "..", "work", "export")
secs = mcheck.sections(mcheck.ORIG)
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.detail = True
text = next(s for s in secs if s[0] == ".text"); rdata = next(s for s in secs if s[0] == ".rdata")
TLO, THI = text[2], text[2] + text[1]

def in_text(v): return TLO <= v < THI

exp = {}
for l in open(os.path.join(EXP, "funcs.jsonl")):
    d = json.loads(l); exp[int(d["addr"], 16)] = d
import fnindex                                   # index = sizes/boundaries
for _va, _d in exp.items():
    if fnindex.size(_va) is not None: _d["size"] = fnindex.size(_va)
# vtable slots: Ghidra classes + runs of code pointers in .rdata
vslot = collections.defaultdict(set)
for l in open(os.path.join(EXP, "classes_live.tsv")):
    c = l.rstrip("\n").split("\t")
    if c[0] == "class" or len(c) < 4: continue
    for s in c[3].split(";"):
        p = s.split(":")
        if len(p) >= 2: vslot[int(p[1], 16)].add(c[0])
rb = mcheck.read_bytes(mcheck.ORIG, secs, rdata[2], rdata[1])
vals = [struct.unpack_from("<I", rb, i)[0] for i in range(0, len(rb) - 3, 4)]
RLO, RHI = rdata[2], rdata[2] + rdata[1]
# a code-pointer table is a vtable only if some function stores its address as a vptr (mov dword ptr [reg], imm)
_VS = re.compile(rb"\xc7[\x00-\x07]")
vtstart = set()
for d in exp.values():
    b = mcheck.read_bytes(mcheck.ORIG, secs, int(d["addr"], 16), d["size"]) or b""
    for m in _VS.finditer(b):
        if m.group(0)[1] & 7 in (4, 5): continue                  # sib / disp32 forms: not a plain [reg]
        if m.end() + 4 <= len(b):
            v = struct.unpack_from("<I", b, m.end())[0]
            if RLO <= v < RHI: vtstart.add(v)
for start in vtstart:
    k = (start - rdata[2]) // 4
    while 0 <= k < len(vals) and vals[k] in exp:
        if not vslot[vals[k]]: vslot[vals[k]].add("vt_%08X" % start)
        k += 1

def insns(va, size):
    b = mcheck.read_bytes(mcheck.ORIG, secs, va, size) or b""
    return list(md.disasm(b, va))

def regs_rw(ins):
    try:
        r, w = ins.regs_access()
    except capstone.CsError:
        return set(), set()
    return {ins.reg_name(x) for x in r}, {ins.reg_name(x) for x in w}

FAM = {"ecx": "ecx", "cx": "ecx", "cl": "ecx", "ch": "ecx", "edx": "edx", "dx": "edx", "dl": "edx", "dh": "edx"}
def entry_reads(il):
    """ecx/edx read before written, scanning straight-line code from the entry up to the first call, jump or ret"""
    written, read = set(), set()
    for ins in il:
        if ins.mnemonic == "push" and ins.op_str in ("ecx", "edx"): continue        # frame slot, not a use
        if ins.mnemonic == "xor" and ins.op_str in ("ecx, ecx", "edx, edx"): written.add(ins.op_str[:3]); continue
        r, w = regs_rw(ins)
        read |= {FAM[x] for x in r if x in FAM} - written
        written |= {FAM[x] for x in w if x in FAM}
        if ins.mnemonic in ("call", "ret") or ins.mnemonic.startswith("j"): break
    return read

def features(va, size):
    il = insns(va, size)
    rd = entry_reads(il)
    ret_n = any(i.mnemonic == "ret" and i.op_str for i in il)
    vstore = None
    for ins in il:
        if ins.mnemonic == "mov" and re.match(r"dword ptr \[e[a-z]{2}\], 0x[0-9a-f]+$", ins.op_str):
            v = int(ins.op_str.split(", ")[1], 16)
            if RLO <= v < RHI: vstore = v; break
    return dict(ecx_in="ecx" in rd, edx_in="edx" in rd, ret_n=ret_n, vstore=vstore)

_site_cache = {}
def site_ecx(va):
    d = exp.get(va); hits = tot = 0
    for c in (d or {}).get("callers", []):
        cva = int(c, 16); cd = exp.get(cva)
        if not cd: continue
        if cva not in _site_cache: _site_cache[cva] = insns(cva, cd["size"])
        il = _site_cache[cva]
        for k, ins in enumerate(il):
            if ins.mnemonic == "call" and ins.op_str == hex(va):
                tot += 1; wecx = wedx = False
                for p in il[max(0, k - 6):k][::-1]:
                    r, w = regs_rw(p)
                    if p.mnemonic == "call" or p.mnemonic.startswith("j"): break
                    if "ecx" in w and not wecx: wecx = True
                    if "edx" in w and not wedx: wedx = True
                hits += wecx and not wedx
    return (hits / tot if tot else None), tot

def caller_class(va):
    c = collections.Counter(exp[int(x, 16)].get("ns") for x in exp.get(va, {}).get("callers", []) if int(x, 16) in exp and exp[int(x, 16)].get("ns"))
    return c.most_common(1)[0][0] if c else ""

def verdict(f, se):
    if f["vslot"] or f["vstore"]: return "method"
    if f["ecx_in"] and f["edx_in"]: return "fastcall-free"
    if f["ecx_in"] and (se is None or se >= 0.5): return "method"
    if not f["ecx_in"] and (se is None or se < 0.3): return "free"
    return "unclear"

MEMBER = re.compile(r"^\?\?[01]|^\?[^@]+@[^@].*@@[ABEFIJMNQRUV]")
FREE = re.compile(r"^\?[^@]+@@[YZ]|^_|^[A-Za-z]")
def truth(sym):
    if MEMBER.match(sym): return "method"
    if re.match(r"^\?[^@]+@@Y[IG]", sym) and "@@YI" in sym: return "fastcall-free"
    if FREE.match(sym): return "free"
    return None

def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(HERE, "free_class.tsv")
    res = json.load(open(os.path.join(HERE, "results.json"))); passed = set(res["pass_list"])
    rows = P.load_manifest(); by_va = {r["va"]: r for r in rows if r["kind"] == "func"}
    game = [f for f in P.load_functions() if f[0] < P.CRT_START and not (P.ASM_RANGE[0] <= f[0] < P.ASM_RANGE[1])]
    conf = collections.Counter(); outrows = []
    for va, size, _ in game:
        d = exp.get(va, {})
        if d.get("ns"): continue                                     # Ghidra already gave it a class
        f = features(va, size); f["vslot"] = sorted(vslot.get(va, ()))
        se, nsite = site_ecx(va); v = verdict(f, se)
        r = by_va.get(va); done = bool(r and r["name"] in passed)
        if done:
            t = truth(r.get("sym") or r.get("cand") or "")
            if t: conf[(t, v)] += 1
            continue
        cls = (f["vslot"][0] if f["vslot"] else "") or ("vptr_%08X" % f["vstore"] if f["vstore"] else "") or (caller_class(va) if v == "method" else "")
        outrows.append((va, size, v, cls, f["ecx_in"], f["edx_in"], f["ret_n"], "" if se is None else round(se, 2), nsite, d.get("conv", "")))
    print("validation on byte-matched functions without a Ghidra class (truth from the mangled symbol):")
    for t in ("method", "fastcall-free", "free"):
        n = sum(v for (tt, _), v in conf.items() if tt == t)
        print(f"  truth {t:14s} n={n:5d} -> " + ", ".join(f"{v} {conf[(t, v)]}" for v in ("method", "fastcall-free", "free", "unclear")))
    pm = sum(conf[(t, 'method')] for t in ("method", "fastcall-free", "free")); tm = conf[("method", "method")]
    print(f"  'method' precision {tm}/{pm} = {100.0 * tm / max(pm, 1):.1f} %")
    with open(out, "w") as fo:
        fo.write("va\tsize\tverdict\tclass_hint\tecx_in\tedx_in\tret_n\tsite_ecx\tsites\tghidra_conv\n")
        for r in outrows: fo.write("\t".join("%08X" % r[0] if i == 0 else str(x) for i, x in enumerate(r)) + "\n")
    c = collections.Counter(r[2] for r in outrows); b = collections.Counter()
    for r in outrows: b[r[2]] += r[1]
    print(f"remaining functions without a Ghidra class: {len(outrows)}")
    for k in ("method", "fastcall-free", "free", "unclear"): print(f"  {k:14s} {c[k]:5d} functions {b[k]:9,} B")
    hint = collections.Counter(r[3] for r in outrows if r[2] == "method" and r[3])
    print(f"  methods with a class hint: {sum(hint.values())} in {len(hint)} classes; top: {hint.most_common(8)}")
    print("wrote", out)

if __name__ == "__main__":
    main()
