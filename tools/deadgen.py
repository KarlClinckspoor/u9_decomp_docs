#!/usr/bin/env python3
"""deadgen.py: code in .text that no index row covers (mostly dead code the linker kept), as assembly.
maintainer decision 2026-12-16: add it as assembly for now, counted as such; may be revisited.

  deadgen.py rows    add index rows (grouping 'dead' = nothing references it, 'unindexed' = reached by a jump,
                     call, or stored address) for every 16-aligned unindexed code run below the CRT
  deadgen.py gen     write asm/dead.s (one section per row, labels for internal targets, absolute symbols for
                     outside targets); instructions GNU as does not reproduce get an encoding prefix, then .byte
  deadgen.py check   assemble, link every section at its original address, compare with u9.exe;
                     writes dead_results.json {pass: [va...], byte_lines: n} (read by progress.py)
"""
import os, re, sys, json, struct, subprocess, bisect
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, 'tools'))
import mcheck, fnindex, vc5
from progress import ASM_RANGE, CRT_START
H = vc5.ROOT; SRC = os.path.join(H, "asm", "dead.s"); TMP = os.path.join(H, 'build', 'try'); os.makedirs(TMP, exist_ok=True)
secs = mcheck.sections(mcheck.ORIG)
T = [x for x in secs if x[0] == ".text"][0]; T0 = T[2]
TB = mcheck.read_bytes(mcheck.ORIG, secs, T0, CRT_START - T0)
FILL = (b"\x8b\xff", b"\x8d\x49\x00", b"\x8d\x64\x24\x00", b"\x8d\xa4\x24\x00\x00\x00\x00", b"\x8d\x9b\x00\x00\x00\x00")
GROUPS = ("dead", "unindexed", "deaddata")   # deaddata: jump tables, import stubs (deadfn.py 2026-12-23)

def runs():
    """16-aligned code runs that no index row covers (switch tables of the previous row are skipped)."""
    ix = fnindex.load(); cov = bytearray(len(TB))
    for va, e in ix.items():
        if T0 <= va < CRT_START and e["grouping"] not in GROUPS:
            a = va - T0; cov[a:a + e["size"]] = b"\1" * min(e["size"], len(TB) - a)
    st = sorted(v for v, e in ix.items() if e["grouping"] not in ("eh", "fragment", "filler") + GROUPS)
    out = []; p = 0
    while p < len(TB):
        if cov[p] or TB[p] in (0xCC, 0x90): p += 1; continue
        q = p
        while q < len(TB) and not cov[q]: q += 1
        k = bisect.bisect_right(st, T0 + p) - 1; pf = st[k] if k >= 0 else 0; pe = pf + ix[pf]["size"] if pf else 0
        r = p
        while r < q:
            f = next((x for x in FILL if TB[r:r + len(x)] == x), None)
            if TB[r] in (0xCC, 0x90): r += 1; continue
            if f: r += len(f); continue
            a = T0 + r
            if a % 4 == 0 and r + 4 <= q and pf and pf <= struct.unpack_from("<I", TB, r)[0] < pe:
                while r + 4 <= q and pf <= struct.unpack_from("<I", TB, r)[0] < pe: r += 4
                while r < q and TB[r] < 0x40 and (T0 + r) % 16: r += 1
                continue
            if a % 16 == 0:
                e = r
                while e < q and not (TB[e] == 0xCC and (e + 1 >= q or TB[e + 1] in (0xCC, 0x90))): e += 1
                body = TB[r:e].rstrip(b"\x90\xcc")
                if len(body) >= 1 and not (ASM_RANGE[0] <= a < ASM_RANGE[1]): out.append((a, len(body)))
                r = e; continue
            r += 1
        p = q
    return out

def cmd_rows():
    rs = runs()
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    targets = set()
    for va, e in fnindex.load().items():                 # direct calls/jumps from indexed code
        if e["grouping"] in ("eh",) or not (T0 <= va < CRT_START): continue
        for i in md.disasm(TB[va - T0: va - T0 + e["size"]], va):
            if (i.mnemonic == "call" or i.mnemonic.startswith("j")) and i.op_str.startswith("0x"): targets.add(int(i.op_str, 16))
    data = set()
    for name, size, va, off in secs:
        if name.startswith(".text") or name == ".bss": continue
        b = mcheck.read_bytes(mcheck.ORIG, secs, va, size) or b""
        for j in range(0, len(b) - 3, 4): data.add(struct.unpack_from("<I", b, j)[0])
    p = fnindex.INDEX; L = open(p).read().rstrip("\n").split("\n"); hdr = L[0].split("\t")
    have = {l.split("\t")[0] for l in L[1:]}
    new = []
    for a, n in rs:
        if "%08X" % a in have: continue
        g = "unindexed" if (a in targets or a in data or struct.pack("<I", a) in TB) else "dead"
        row = {h: "" for h in hdr}
        row.update(address="%08X" % a, end="%08X" % (a + n - 1), size=str(n), name="%s_%06X" % (g, a),
                   file="asm/dead.s", grouping=g, callers="0", call_sites="0", data_refs="0", decompiled="no")
        new.append("\t".join(row[h] for h in hdr))
    body = sorted(L[1:] + new, key=lambda l: l.split("\t")[0])
    open(p, "w").write("\n".join([L[0]] + body) + "\n")
    print("added %d rows (%d B): dead %d, unindexed %d" % (len(new), sum(n for _, n in rs),
          sum(1 for l in new if "\tdead\t" in l), sum(1 for l in new if "\tunindexed\t" in l)))

def rows():
    pure = {va for va, k in fnindex.asm_functions().items() if k == "pure"}      # listed hand-written functions (maintainer 2026-12-22)
    return sorted((va, e["size"]) for va, e in fnindex.load().items() if e["grouping"] in GROUPS or va in pure)

def sweep(va, n):
    path = os.path.join(TMP, "dead.bin"); open(path, "wb").write(TB[va - T0: va - T0 + n])
    t = subprocess.run(["objdump", "-D", "-b", "binary", "-m", "i386", "-Mintel", "--insn-width=16",
                        "--adjust-vma=%#x" % va, path], capture_output=True, text=True).stdout
    R = []
    for l in t.split("\n"):
        m = re.match(r"\s*([0-9a-f]+):\t((?:[0-9a-f]{2} )+)\s*\t?(.*)", l)
        if m: R.append((int(m[1], 16), bytes.fromhex(m[2]), re.sub(r"\s+", " ", m[3]).strip()))
    return R

BR = re.compile(r"^((?:j\w+|call|loop\w*|jecxz|jcxz) )0x([0-9a-f]+)$")
def gen(fix, raw, R):
    out = ["# Code in .text that no index row covers: mostly dead code kept by the 1999 linker (GENERATED by deadgen.py gen).",
           "# One section per index row (grouping dead / unindexed), linked at its original address.",
           "\t.intel_syntax noprefix", ""]
    ext = set()
    for va, n in R:
        I = SW[va]; at = {a for a, _, _ in I}; tg = set()
        for a, b, x in I:
            m = BR.match(x)
            if m and int(m[2], 16) in at: tg.add(int(m[2], 16))
        out.append("\n\t.section .text.d%06X,\"ax\"\n\t.globl dead_%06X\ndead_%06X:" % (va, va, va))
        for a, b, x in I:
            if a in tg and a != va: out.append("L_%06X:" % a)
            m = BR.match(x)
            if a in raw or not m and a not in fix:
                out.append("\t.byte " + ",".join("0x%02x" % c for c in b)); continue
            if m:
                t = int(m[2], 16); mn = m[1].strip()
                if t not in at:
                    if len(b) == 2 or not mn.startswith(("j", "call")): out.append("\t.byte " + ",".join("0x%02x" % c for c in b)); continue
                    ext.add(t); out.append("\t%s ext_%06X" % (mn, t)); continue
                lab = "dead_%06X" % t if t == va else "L_%06X" % t
                long_ = len(b) >= 5 and mn != "call"
                out.append("\t%s%s %s" % ("{disp32} " if long_ else "", mn, lab)); continue
            out.append("\t" + fix[a] + x)
    hdr = ["\t.set ext_%06X, 0x%X" % (t, t) for t in sorted(ext)]
    open(SRC, "w").write("\n".join(out[:4] + hdr + out[4:]) + "\n")

def isolated_encodings(texts):
    """{(variant, text): bytes} assembling each line alone (between labels) in one file per variant."""
    res = {}
    for v in ("", "{load} ", "{store} ", "{disp32} ", "{disp8} "):
        src = os.path.join(TMP, "iso.s"); o = os.path.join(TMP, "iso.o"); bn = os.path.join(TMP, "iso.bin")
        L = ["\t.intel_syntax noprefix", "\t.text"]
        for k, t in enumerate(texts): L += ["i%d:" % k, "\t" + v + t]
        L.append("i%d:" % len(texts)); open(src, "w").write("\n".join(L) + "\n")
        r = subprocess.run(["as", "--32", "-o", o, src], capture_output=True, text=True)
        badl = {int(m[1]) for m in re.finditer(r"iso\.s:(\d+): Error", r.stderr)}
        if badl:                                                # drop rejected lines and retry once
            keep = [t for k, t in enumerate(texts) if 4 + 2 * k not in badl]
            L = ["\t.intel_syntax noprefix", "\t.text"]
            for k, t in enumerate(keep): L += ["i%d:" % k, "\t" + v + t]
            L.append("i%d:" % len(keep)); open(src, "w").write("\n".join(L) + "\n")
            r = subprocess.run(["as", "--32", "-o", o, src], capture_output=True, text=True)
            if r.returncode: continue
        else: keep = texts
        subprocess.run(["objcopy", "-O", "binary", "-j", ".text", o, bn], check=True)
        blob = open(bn, "rb").read()
        sym = {}
        for l in subprocess.run(["nm", o], capture_output=True, text=True).stdout.split("\n"):
            p = l.split()
            if len(p) == 3 and p[2].startswith("i"): sym[int(p[2][1:])] = int(p[0], 16)
        for k, t in enumerate(keep):
            if k in sym and k + 1 in sym: res[(v, t)] = blob[sym[k]:sym[k + 1]]
    return res

def assemble():
    o = os.path.join(TMP, "dead.o"); e = os.path.join(TMP, "dead.elf"); b = os.path.join(TMP, "dead.out"); lds = os.path.join(TMP, "dead.ld")
    r = subprocess.run(["as", "--32", "-o", o, SRC], capture_output=True, text=True)
    if r.returncode: return r.stderr, None
    open(lds, "w").write("SECTIONS {\n" + "".join("  .text.d%06X 0x%X : { *(.text.d%06X) }\n" % (va, va, va) for va, _ in rows()) + "}\n")
    r = subprocess.run(["ld", "-m", "elf_i386", "--no-relax", "-T", lds, "-e", "0", "-o", e, o], capture_output=True, text=True)
    if r.returncode: return r.stderr, None
    subprocess.run(["objcopy", "-O", "binary", e, b], check=True)
    lo = rows()[0][0]
    return "", (lo, open(b, "rb").read())

def built_bytes(img, va, n):
    lo, b = img; return b[va - lo: va - lo + n]

def asm_errors(err):
    """line numbers of assembler errors -> instruction addresses"""
    bad = set(); L = open(SRC).read().split("\n")
    for m in re.finditer(r":(\d+): Error", err):
        k = int(m[1]) - 1; addr = None
        # find the instruction address: count back to the section header, re-walk
        bad.add(k)
    return bad, L

SW = {}
def cmd_gen():
    R = rows(); fix = {}; raw = set()
    for va, n in R: SW[va] = sweep(va, n)
    plain = {}
    for va, n in R:
        for a, b, x in SW[va]:
            if BR.match(x) or not x.strip() or "(bad)" in x or "eiz" in x: continue
            plain.setdefault(x, []).append((a, b))
    enc = isolated_encodings(sorted(plain))
    for x, uses in plain.items():
        for a, b in uses:
            v = next((v for v in ("", "{load} ", "{store} ", "{disp32} ", "{disp8} ") if enc.get((v, x)) == b), None)
            if v is None: raw.add(a)
            else: fix[a] = v
    gen(fix, raw, R)
    err, img = assemble()
    if err: print(err[:2000]); sys.exit(1)
    bad = [(a, x) for va, n in R for a, q, x in SW[va] if built_bytes(img, a, len(q)) != q]
    for a, x in bad: raw.add(a); fix.pop(a, None)
    if bad:
        print("%d instructions differ in place (branch forms) -> .byte" % len(bad), [(hex(a), x) for a, x in bad[:4]])
        gen(fix, raw, R)
    n_ins = sum(len(SW[va]) for va, _ in R)
    print("written %s: %d rows, %d instructions: %d as text (%d with an encoding prefix), %d as .byte" % (
        SRC, len(R), n_ins, n_ins - len(raw), sum(1 for v in fix.values() if v), len(raw)))

def cmd_check():
    err, img = assemble()
    if err: print(err[:2000]); sys.exit(1)
    ok = [va for va, n in rows() if built_bytes(img, va, n) == TB[va - T0: va - T0 + n]]
    nb = sum(1 for l in open(SRC) if l.startswith("\t.byte"))
    json.dump({"pass": ok, "byte_lines": nb}, open(os.path.join(H, 'build', 'dead_results.json'), "w"))
    print("dead/unindexed code: %d/%d rows identical (%d .byte lines)" % (len(ok), len(rows()), nb))

if __name__ == "__main__":
    {"rows": cmd_rows, "gen": cmd_gen, "check": cmd_check}[sys.argv[1]]()
