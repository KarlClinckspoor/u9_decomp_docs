#!/usr/bin/env python3
"""equiv.py: input/output equivalence check of a candidate function against u9.exe (R8 prototype).

Both functions run in ONE emulated copy of the original image (Unicorn). The candidate's
code is copied out of the linked candidate exe and re-relocated from its .obj COFF
relocations: every reference that resolves to a manifest row is pointed at the ORIGINAL
address, so callees, globals and vtables are the real ones and nothing is mocked. Callees
really run. Imports are stubbed (a small table) or end the run as an event.

Per seed, both sides start from the same state: registers, stack arguments and lazily
mapped memory whose contents are a function of (seed, address). Compared per seed:
  - how the run ended (return, fault address, wild jump target, import, timeout)
  - the return value (by the decorated name's return type: void, al, ax, eax, edx:eax, st0)
  - esp after return and the callee-saved registers ebx esi edi ebp
  - the final value of every byte written outside the stack
Coverage = share of the original function's instructions executed over all seeds.

Verdict: EQUIV (all seeds agree, coverage >= --min-cov, at least one normal return),
DIFF (some seed disagrees; the first difference is printed), UNTESTED (agree but coverage or
returns too low), ERROR (candidate could not be located/relocated).
This is a test, not a proof. It never counts as a byte match.

Usage (run from the project folder):
  uv run python equiv.py <manifest name> [more names]       build outputs (candidate.exe, obj/)
  uv run python equiv.py --try <name> [--rows extra.tsv]    try.py outputs (build/try/cand.exe, build/try/*.obj)
  options: --seeds N (64)  --min-cov F (0.9)  --exe X --map X.map --objdir D --manifest M  -v  --json
  --show            print the call logs of the first differing seed, symbolized
  --calibrate [N]   run every PASS row of results.json (or the first N) and summarise
  --sweep <names>   branch sweep of the ORIGINAL only (no candidate needed): map the inputs that
                    reach every jump direction / table case, save the covering seeds as the
                    function's suite (equiv_suite/<VA>.json) and list the edges still unreached
  --no-sweep        check: do not sweep a function without a suite (a saved suite is still used)
  --resweep         check: sweep again even when a valid suite is saved
  --sweep-secs S    stop the sweep's guided rounds after S seconds (30)
A check replays the function's suite after its random seeds; a function without one is swept
first (once; later checks, workers included, reuse the file).
"""
import os, sys, re, struct, bisect, hashlib, json, glob, time
from unicorn import Uc, UcError, UC_ARCH_X86, UC_MODE_32, UC_PROT_ALL, UC_PROT_READ, UC_PROT_EXEC, \
    UC_HOOK_MEM_PROT, UC_MEM_WRITE_PROT, \
    UC_HOOK_MEM_UNMAPPED, UC_HOOK_MEM_WRITE, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_MEM_READ, \
    UC_MEM_FETCH_UNMAPPED, UC_MEM_READ_UNMAPPED, UC_MEM_WRITE_UNMAPPED
from unicorn.x86_const import *
import capstone

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import mcheck  # noqa: E402

ORIG = mcheck.ORIG
PAGE = 0x1000

# ---------------------------------------------------------------- PE / COFF parsing

class PE:
    def __init__(self, path):
        self.path = path
        d = self.data = open(path, "rb").read()
        pe = struct.unpack_from("<I", d, 0x3C)[0]
        nsec, = struct.unpack_from("<H", d, pe + 6)
        optsz, = struct.unpack_from("<H", d, pe + 20)
        opt = pe + 24
        self.base, = struct.unpack_from("<I", d, opt + 28)
        self.image_size, = struct.unpack_from("<I", d, opt + 56)
        imp_rva, imp_sz = struct.unpack_from("<II", d, opt + 96 + 8)
        self.secs = []
        for i in range(nsec):
            o = opt + optsz + 40 * i
            name = d[o:o + 8].rstrip(b"\0").decode("latin1")
            vsz, va, rsz, rptr = struct.unpack_from("<IIII", d, o + 8)
            ch, = struct.unpack_from("<I", d, o + 36)
            self.secs.append(dict(name=name, va=self.base + va, vsize=max(vsz, rsz), rsize=rsz,
                                  rptr=rptr, exec=bool(ch & 0x20000000), write=bool(ch & 0x80000000)))
        self.iat = {}      # iat slot va -> "dll!name"
        if imp_rva:
            o = self.rva2off(imp_rva)
            while True:
                oft, _, _, name_rva, ft = struct.unpack_from("<IIIII", d, o)
                if not name_rva:
                    break
                dll = self.cstr(name_rva).lower()
                thunk = oft or ft
                k = 0
                while True:
                    t, = struct.unpack_from("<I", d, self.rva2off(thunk) + 4 * k)
                    if not t:
                        break
                    nm = ("#%d" % (t & 0xFFFF)) if t & 0x80000000 else self.cstr(t + 2)
                    self.iat[self.base + ft + 4 * k] = dll + "!" + nm
                    k += 1
                o += 20

    def rva2off(self, rva):
        for s in self.secs:
            if s["va"] - self.base <= rva < s["va"] - self.base + s["vsize"]:
                return s["rptr"] + rva - (s["va"] - self.base)
        raise ValueError("rva %x" % rva)

    def cstr(self, rva):
        o = self.rva2off(rva)
        return self.data[o:self.data.index(b"\0", o)].decode("latin1")

    def sec_of(self, va):
        for s in self.secs:
            if s["va"] <= va < s["va"] + s["vsize"]:
                return s
        return None

    def read(self, va, n):
        s = self.sec_of(va)
        if not s:
            return None
        off = va - s["va"]
        raw = self.data[s["rptr"] + off: s["rptr"] + min(off + n, s["rsize"])] if off < s["rsize"] else b""
        return raw + b"\0" * (n - len(raw))


class COFF:
    def __init__(self, path):
        d = open(path, "rb").read()
        mach, nsec, _, symptr, nsym, optsz, _ = struct.unpack_from("<HHIIIHH", d, 0)
        strtab = symptr + 18 * nsym
        def nm(raw):
            if raw[:4] == b"\0\0\0\0":
                o = strtab + struct.unpack_from("<I", raw, 4)[0]
                return d[o:d.index(b"\0", o)].decode("latin1")
            return raw.rstrip(b"\0").decode("latin1")
        self.secs = []
        for i in range(nsec):
            o = 20 + optsz + 40 * i
            name = d[o:o + 8].rstrip(b"\0").decode("latin1")
            if name.startswith("/"):
                so = strtab + int(name[1:])
                name = d[so:d.index(b"\0", so)].decode("latin1")
            size, rptr, relptr, _, nrel, _, ch = struct.unpack_from("<IIIIHHI", d, o + 16)
            rel = [struct.unpack_from("<IIH", d, relptr + 10 * k) for k in range(nrel)]
            self.secs.append(dict(name=name, size=size, rel=rel, ch=ch,
                                  raw=d[rptr:rptr + size] if rptr else b"\0" * size))
        self.syms = {}
        i = 0
        while i < nsym:
            o = symptr + 18 * i
            name = nm(d[o:o + 8])
            val, sec, typ, cls, naux = struct.unpack_from("<IhHBB", d, o + 8)
            self.syms[i] = dict(name=name, val=val, sec=sec, typ=typ, cls=cls)
            i += 1 + naux

    def defined(self):
        return {s["name"]: s for s in self.syms.values() if s["sec"] > 0 and s["cls"] in (2, 3)}

# ---------------------------------------------------------------- decorated-name return type

def ret_kind(dname):
    """'void' | 'al' | 'ax' | 'eax' | 'edx:eax' | 'st0' | 'unknown' from an MSVC decorated name."""
    if not dname.startswith("?") or "@@" not in dname:
        return "unknown"
    code = dname.split("@@", 1)[1]
    if not code:
        return "unknown"
    if code[0] in "YZ":            # global function: Y + cc + ret
        r = code[2:]
    elif code[0] in "STKLCD":      # static member (private/protected/public): access + cc + ret
        r = code[2:]
    else:                          # member: access + this-cv + cc + ret
        r = code[3:]
    if r.startswith("?"):          # cv-qualified return (?B...)
        r = r[2:]
    if not r:
        return "unknown"
    if r[0] == "X":
        return "void"
    if r[0] in "CDE" or r.startswith("_N"):
        return "al"
    if r[0] in "FG":
        return "ax"
    if r[0] in "MNO":
        return "st0"
    if r.startswith(("_J", "_K")):
        return "edx:eax"
    if r[0] in "VUT":              # struct returned by value: hidden pointer, eax = pointer
        return "eax"
    return "eax"

# ---------------------------------------------------------------- memory layout

IMPORT_BASE = 0x02000000      # one 16-byte slot per orig import
SCRATCH_CODE = 0x03000000
SCRATCH_DATA = 0x03400000
TIB = 0x03800000
STACK_LO, STACK_HI = 0x0E000000, 0x0F000000
ESP0 = 0x0EF00000
SENTINEL = 0x0DEAD000
HEAP, HEAP_SIZE = 0x60000000, 0x01000000
LAZY_PTR_LO, LAZY_PTR_SPAN = 0x40000000, 0x01000000
LOW_GUARD = 0x10000
NULL_TOLERANT = True      # reads through null/small pointers return generated data

# stdcall import stubs: name -> (arg bytes, return value or callable(uc, args) -> eax)
IMPORT_STUBS = {
    "EnterCriticalSection": (4, 0), "LeaveCriticalSection": (4, 0),
    "InitializeCriticalSection": (4, 0), "DeleteCriticalSection": (4, 0),
    "GetTickCount": (0, 1000), "timeGetTime": (0, 1000),
    "GetLastError": (0, 0), "SetLastError": (4, 0),
    "GetCurrentThreadId": (0, 1), "GetCurrentProcess": (0, 0xFFFFFFFF),
    "InterlockedIncrement": (4, "inc"), "InterlockedDecrement": (4, "dec"),
    "HeapAlloc": (12, "alloc"), "HeapFree": (12, 1), "HeapReAlloc": (16, "alloc"),
    "GlobalAlloc": (8, "alloc"), "GlobalFree": (4, 0), "LocalAlloc": (8, "alloc"), "LocalFree": (4, 0),
    "VirtualAlloc": (16, "alloc"), "VirtualFree": (12, 1),
    "OutputDebugStringA": (4, 0), "Sleep": (4, 0),
    "QueryPerformanceCounter": (4, 1),
    "TlsGetValue": (4, 0x50000000), "TlsSetValue": (8, 1), "TlsAlloc": (0, 1),
    "HeapSize": (12, 0x40),                                   # same constant on both sides
    "MessageBoxA": (16, 1), "GetDC": (4, 0x00C0FFEE), "ReleaseDC": (8, 1),
    "SelectPalette": (12, 0x00C0FFE0), "RealizePalette": (4, 0), "CreateEventA": (16, 0x00C0FFE4),
    "SetEvent": (4, 1), "ResetEvent": (4, 1), "CloseHandle": (4, 1),
}


def h32(*parts):
    return int.from_bytes(hashlib.blake2b(repr(parts).encode(), digest_size=4).digest(), "little")


_FLOATS = [struct.unpack("<I", struct.pack("<f", f))[0] for f in (1.0, 0.5, -1.0, 100.0, 0.0, 2.5, -0.25, 1e6)]
_EDGES = (0x7F, 0x80, 0xFF, 0x8000, 0x7FFF, 0xFFFF, 0x80000000, 0x100)
DICT = []          # per-function value dictionary (set by build_dict), shared by both sides
_PAGES = {}
ORIGIN = {}        # seed -> {generated pointer value: address of the slot it was generated in}
ARG_SLOT, REG_SLOT = 0x7F000000, 0x7E000000      # pseudo pages for stack arguments and eax/ecx/edx
BASE = {}          # guided seed -> the seed it copies (all generation uses the base seed)
PLANT = {}         # guided seed -> {address: byte} planted over the base seed's memory
CMP_SITES = {}     # cmp/test address in the orig function -> (insn, fall-through, jcc target, chain)
SWITCH_N = {}      # cmp address guarding a jump table -> highest case index


def base_of(seed):
    return BASE.get(seed, seed)


def overlay(seed, page, content):
    pl = PLANT.get(seed)
    if not pl:
        return content
    b = None
    for a, v in pl.items():
        if page <= a < page + PAGE:
            if b is None:
                b = bytearray(content)
            b[a - page] = v
    return bytes(b) if b is not None else content


def _mix(seed, h, r):
    c = h & 15
    v = h >> 4
    if seed % 5 == 0 and c < 8:        # some seeds lean on zeros (default paths)
        return 0
    if c <= 3:
        return LAZY_PTR_LO + ((v % (LAZY_PTR_SPAN // 16)) * 16)
    if c <= 5:
        if DICT and (v & 1):           # a value the function itself compares against or indexes
            return DICT[(v >> 1) % len(DICT)]
        return 0
    if c == 6:
        return 1
    if c == 7:
        return 2 + v % 14
    if c == 8:
        return 0xFFFFFFFF
    if c == 9:
        return _EDGES[v % 8]
    if c == 10:
        return _FLOATS[v % 8]
    if c == 11:
        return (-(2 + v % 15)) & 0xFFFFFFFF
    if 0x00400000 <= r < 0x01400000:     # never forge pointers into the image: a random
        r ^= 0x80000000                  # 'code pointer' would run mid-instruction garbage
    return r


def gen_page(seed, page):
    """Deterministic 'interesting' dwords for one page; same for both sides of a seed."""
    k = (seed, page)
    p = _PAGES.get(k)
    if p is None:
        if len(_PAGES) > 20000:
            _PAGES.clear()
        b = base_of(seed)
        raw = struct.unpack("<2048I", hashlib.shake_128(b"%d:%d" % (b, page)).digest(8192))
        vals = [_mix(b, raw[2 * i], raw[2 * i + 1]) for i in range(1024)]
        p = _PAGES[k] = overlay(seed, page, struct.pack("<1024I", *vals))
        org = ORIGIN.setdefault(seed, {})
        for i, v in enumerate(vals):
            if v >= 0x10000 and v not in org:            # anything usable as a pointer
                org[v] = page + 4 * i
    return p


def gen_dword(seed, addr):
    o = addr & 0xFFC
    return struct.unpack_from("<I", gen_page(seed, addr & ~(PAGE - 1)), o)[0]


def build_dict(ctx, row):
    """immediates of the orig function (and +-1), plus the first entries of every global it
    addresses: keys a table lookup can actually find."""
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    vals = set()
    for i in md.disasm(ctx.orig.read(row["va"], row["size"]), row["va"]):
        if i.mnemonic.startswith("j") or i.mnemonic in ("call", "loop", "jecxz"):
            continue
        for op in i.operands:
            if op.type == capstone.x86.X86_OP_IMM:
                x = op.imm & 0xFFFFFFFF
                vals |= {x, (x + 1) & 0xFFFFFFFF, (x - 1) & 0xFFFFFFFF}
                tgt = x
            elif op.type == capstone.x86.X86_OP_MEM and op.mem.base == 0 and op.mem.disp:
                tgt = op.mem.disp & 0xFFFFFFFF
            else:
                continue
            sec = ctx.orig.sec_of(tgt)
            if sec and not sec["exec"] and tgt < ctx.bss_lo:
                raw = ctx.orig.read(tgt, 256)
                for k in range(0, 256, 4):
                    d, = struct.unpack_from("<I", raw, k)
                    vals |= {d, d & 0xFFFF, d >> 16}
    vals.discard(0)
    vals = {x for x in vals if not any(lo <= x < hi + 16 for lo, hi in ctx.text)}   # no code pointers
    global DICT
    DICT[:] = sorted(vals)[:4096]
    _PAGES.clear()
    ORIGIN.clear()

# ---------------------------------------------------------------- candidate extraction

class Ctx:
    """Everything shared by the checks against one candidate build."""
    def __init__(self, exe, mapf, objs, manifests):
        self.orig = PE(ORIG)
        self.cand = PE(exe)
        self.syms = {}
        for line in open(mapf):
            m = re.match(r"\s*\d+:[0-9a-f]+\s+(\S+)\s+([0-9a-f]{8})\b", line)
            if m:
                self.syms[m.group(1)] = int(m.group(2), 16)
        mcheck._EXE_OF[id(self.syms)] = (self.syms, exe)      # static: rows look into the objects (mcheck.static_sym)
        self.sym_by_va = sorted((v, n) for n, v in self.syms.items())
        self.sym_vas = [v for v, _ in self.sym_by_va]
        self.rows = []
        for m in manifests:
            self.rows += mcheck.load_manifest(m)
        ent = []
        self.row_by_cand = {}
        for i, r in enumerate(self.rows):
            try:
                n, v = mcheck.find_cand_sym(self.syms, r["cand"])
            except SystemExit:
                continue
            r["cand_va"], r["cand_name"] = v, n
            if r["cand"].startswith("static:"): self.syms.setdefault(n, v)
            ent.append((v, r["size"], i, r["kind"]))
            prev = self.row_by_cand.get(n)
            if prev is None or (self.rows[prev]["kind"] == "stub" and r["kind"] != "stub"):
                self.row_by_cand[n] = i
        self.nres = mcheck.Resolver(ent)
        self._fast = sorted(ent, key=lambda e: (e[0], 0 if e[3] == "stub" else 1))
        self._fast_va = [e[0] for e in self._fast]
        self.objs = objs
        self._objidx = None
        self.orig_iat_by_name = {v.split("!", 1)[1]: k for k, v in self.orig.iat.items()}
        # orig image as a flat blob for mapping
        lo = self.orig.base
        hi = max(s["va"] + s["vsize"] for s in self.orig.secs)
        self.img_lo, self.img_hi = lo, (hi + PAGE - 1) & ~(PAGE - 1)
        blob = bytearray(self.img_hi - lo)
        blob[:0x1000] = self.orig.data[:0x1000]
        for s in self.orig.secs:
            raw = self.orig.data[s["rptr"]:s["rptr"] + s["rsize"]]
            blob[s["va"] - lo:s["va"] - lo + len(raw)] = raw
        self.import_slots = {}
        for k, (slot, name) in enumerate(sorted(self.orig.iat.items())):
            fake = IMPORT_BASE + 16 * k
            struct.pack_into("<I", blob, slot - lo, fake)
            self.import_slots[fake] = name
        self.blob = bytes(blob)
        dsec = [s for s in self.orig.secs if s["name"] == ".data"][0]
        self.bss_lo = dsec["va"] + dsec["rsize"]      # zero-initialised tail of .data
        self.data_lo = dsec["va"]                     # initialised .data: plantable (writable state)
        self.text = [(s["va"], s["va"] + s["vsize"]) for s in self.orig.secs if s["exec"]]
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        self.push_cache = {}
        self.pops_cache = {}
        self.mdd = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        self.mdd.detail = True
        fl = []
        for line in open(os.path.join(HERE, 'config', "functions.tsv")):
            p = line.split("\t")
            if len(p) > 2 and re.fullmatch(r"[0-9A-Fa-f]{8}", p[0]) and re.fullmatch(r"[0-9A-Fa-f]{8}", p[1]):
                fl.append((int(p[0], 16), int(p[1], 16) + 1))
        for r in self.rows:
            if r["kind"] == "func":
                fl.append((r["va"], r["va"] + r["size"]))
        fl.sort()
        self.fstarts = [a for a, _ in fl]
        self.fends = [b for _, b in fl]
        self.rdata_blob = [(s["va"], self.orig.read(s["va"], s["vsize"])) for s in self.orig.secs
                           if not s["exec"] and not s["write"]]

    def global_names(self):
        """sorted (va, size, name): manifest rows first, then config/globals.tsv."""
        if getattr(self, "_gn", None) is None:
            d = {}
            gp = os.path.join(HERE, 'config', "globals.tsv")
            if os.path.exists(gp):
                for line in open(gp):
                    p = line.rstrip("\n").split("\t")
                    if len(p) > 3 and re.fullmatch(r"[0-9A-Fa-f]{8}", p[0]):
                        d[int(p[0], 16)] = (int(p[3]) if p[3].isdigit() else 4, p[1])
            for r in self.rows:
                if r["kind"] in ("data", "bss", "func", "stub"):
                    d[r["va"]] = (r["size"], r["name"])
            self._gn = sorted((a, sz, n) for a, (sz, n) in d.items())
        return self._gn

    def func_at(self, a):
        """start of the Ghidra function containing a (config/functions.tsv), else None."""
        i = bisect.bisect_right(self.fstarts, a) - 1
        if i >= 0 and a < self.fends[i]:
            return self.fstarts[i]
        return None

    def after_call(self, a):
        """is a a return site (directly after a call instruction)?"""
        b = self.blob
        o = a - self.img_lo
        if o >= 5 and b[o - 5] == 0xE8:
            return True
        if o >= 2 and b[o - 2] == 0xFF and 0xD0 <= b[o - 1] <= 0xD7:
            return True
        if o >= 3 and b[o - 3] == 0xFF and 0x50 <= b[o - 2] <= 0x57 and b[o - 2] != 0x54:
            return True
        if o >= 4 and b[o - 4] == 0xFF and b[o - 3] == 0x54:                 # call [esp+d8]
            return True
        if o >= 6 and b[o - 6] == 0xFF and (0x90 <= b[o - 5] <= 0x97 or b[o - 5] == 0x15):
            return True
        if o >= 3 and b[o - 3] == 0xFF and b[o - 2] == 0x14:                 # call [r*4+r]
            return True
        if o >= 7 and b[o - 7] == 0xFF and b[o - 6] == 0x14:                 # call [r*4+abs]
            return True
        if o >= 2 and b[o - 2] == 0xFF and 0x10 <= b[o - 1] <= 0x17:          # call [reg]
            return True
        return False

    def objindex(self):
        if self._objidx is None:
            self._objidx = {}
            for o in self.objs:
                try:
                    c = COFF(o)
                except Exception:
                    continue
                for n in c.defined():
                    self._objidx.setdefault(n, o)
        return self._objidx

    def resolve_cand(self, a, exact=False):
        """cand address -> (row, offset) using the manifest rows (func/data win over stub)."""
        i = bisect.bisect_right(self._fast_va, a) - 1
        best = None
        j = i
        while j >= 0 and a - self._fast[j][0] < 0x10000:
            va, size, idx, kind = self._fast[j]
            if va <= a < va + max(size, 1):
                if best is None or va > best[0] or (va == best[0] and kind != "stub"):
                    best = (va, idx, kind)
            j -= 1
        if best is None:
            return None if exact else self.nres.resolve_ext(a)
        return best[1], a - best[0]

    def map_sym_at(self, a):
        i = bisect.bisect_right(self.sym_vas, a) - 1
        if i < 0:
            return None, None, None
        v, n = self.sym_by_va[i]
        nxt = self.sym_vas[i + 1] if i + 1 < len(self.sym_vas) else v + 16
        return n, v, nxt


class Candidate:
    """The candidate function relocated into orig address space."""
    def __init__(self, ctx, row):
        self.ctx, self.row = ctx, row
        self.warn = []
        if "cand_va" not in row:
            raise RuntimeError("candidate symbol not in map: " + row["cand"])
        self.cva, self.dname = row["cand_va"], row["cand_name"]
        objp = ctx.objindex().get(self.dname)
        if not objp:
            raise RuntimeError("no .obj defines " + self.dname)
        coff = COFF(objp)
        sym = coff.defined()[self.dname]
        sec = coff.secs[sym["sec"] - 1]
        later = sorted(s["val"] for s in coff.syms.values()
                       if s["sec"] == sym["sec"] and s["cls"] in (2, 3) and s["val"] > sym["val"]
                       and not s["name"].startswith("."))
        end = later[0] if later else sec["size"]
        self.length = end - sym["val"]
        code = bytearray(ctx.cand.read(self.cva, self.length))
        self.priv = {}           # cand private symbol va -> scratch address
        self.pcode = []          # (lo, hi) of private code symbols (e.g. atexit thunks) in scratch data
        self.data = bytearray()
        for off, symi, typ in sec["rel"]:
            if not (sym["val"] <= off < end):
                continue
            p = off - sym["val"]
            v, = struct.unpack_from("<I", code, p)
            rs = coff.syms.get(symi, {})
            if typ in (6, 7):           # DIR32 / DIR32NB: absolute cand address
                t = self.translate(v, rs)
                struct.pack_into("<I", code, p, t)
            elif typ == 0x14:           # REL32
                tgt = (self.cva + p + 4 + v) & 0xFFFFFFFF
                t = self.translate(tgt, rs)
                struct.pack_into("<I", code, p, (t - (SCRATCH_CODE + p + 4)) & 0xFFFFFFFF)
            else:
                self.warn.append("reloc type %#x at +%#x ignored" % (typ, p))
        self.code = bytes(code)
        self.ret = ret_kind(self.dname)

    def orig_thunk(self, sva, raw):
        """a compiler thunk (atexit destructor) emitted after the candidate function: the orig
        copy sits after the orig function, at the same offset for an exact match, else at the
        first 16-aligned spot after it with the same bytes up to the ret"""
        ctx, row = self.ctx, self.row
        body = raw
        for i in ctx.md.disasm(raw, sva):
            if i.mnemonic in ("ret", "jmp"):
                body = raw[:i.address - sva + i.size]
                break
        if len(body) > 8:                    # only tiny thunks: relocated operands would differ
            return None
        used = set(self.priv.values())
        guess = row["va"] + (sva - self.cva)
        spots = [guess] + list(range((row["va"] + row["size"] + 15) & ~15, row["va"] + row["size"] + 0x200, 16))
        for a in spots:
            if a not in used and ctx.orig.read(a, len(body)) == body and ctx.func_at(a) != a:
                return a
        return None

    def translate(self, v, rsym=None):
        ctx = self.ctx
        if self.cva <= v < self.cva + self.length:
            return SCRATCH_CODE + (v - self.cva)
        if (rsym or {}).get("sec") == -1:               # absolute symbol (__except_list = 0)
            return v
        # by symbol name first (exact: the linker's own view, immune to one-past-end ambiguity)
        nm = (rsym or {}).get("name")
        if nm and nm in ctx.row_by_cand and nm in ctx.syms:
            row = ctx.rows[ctx.row_by_cand[nm]]
            return row["va"] + ((v - ctx.syms[nm]) & 0xFFFFFFFF)
        named = nm and not nm.startswith(".") and nm in ctx.syms
        if v in ctx.cand.iat:
            name = ctx.cand.iat[v].split("!", 1)[1]
            if name in ctx.orig_iat_by_name:
                return ctx.orig_iat_by_name[name]
            self.warn.append("import %s not imported by u9.exe" % name)
            return 0
        r = None if named else ctx.resolve_cand(v, exact=True)
        if r:
            row, off = ctx.rows[r[0]], r[1]
            return row["va"] + off
        # private: literals, float constants, EH tables, unaliased globals
        n, sva, nxt = ctx.map_sym_at(v)
        if n is None:
            self.warn.append("unresolved %#x" % v)
            return v
        if sva not in self.priv:
            size = min(nxt - sva, 4096)
            raw = ctx.cand.read(sva, size) or b"\0" * size
            sec = ctx.cand.sec_of(sva)
            hit = None
            if sec and not sec["write"] and not sec["exec"]:
                # read-only constant: use an identical copy in the orig image if there is one
                key = raw if (n.startswith("??_C@") or n.startswith("__real@")) else None
                if key and n.startswith("??_C@"):
                    key = raw[:raw.index(b"\0") + 1] if b"\0" in raw else raw
                if key and n.startswith("__real@"):
                    key = raw[:8] if n.startswith("__real@8") else raw[:4]
                if key:
                    for base, blob in ctx.rdata_blob:
                        k = blob.find(key)
                        if k >= 0:
                            hit = base + k
                            break
            if hit is None and sec and sec["exec"]:
                hit = self.orig_thunk(sva, raw)
            if hit is not None:
                self.priv[sva] = hit
            else:
                while len(self.data) % 16:
                    self.data.append(0)
                self.priv[sva] = SCRATCH_DATA + len(self.data)
                self.data += raw
                kind = "writable" if sec and sec["write"] else "CODE (no orig address)" if sec and sec["exec"] else "const"
                if sec and sec["exec"]:
                    self.pcode.append((self.priv[sva], self.priv[sva] + max(len(raw), 1)))
                self.warn.append("private %s symbol %s" % (kind, n))
        return self.priv[sva] + (v - sva)

# ---------------------------------------------------------------- one emulated run

class Run:
    def __init__(self, ctx, seed, entry, own_lo, own_hi, cand=None, budget=300_000, scratch=None, trace=False):
        self.ctx, self.seed = ctx, seed
        self.own_lo, self.own_hi = own_lo, own_hi
        self.writes = {}
        self.is_cand = cand is not None
        self.pcode = cand.pcode if cand else []
        self.end = None
        self.prev_f = None
        self.nfault = 0
        self.last_blk = self._prev_blk = self._cur_blk = None
        self.nphantom = 0
        self.callee = None       # the callee of own code we are inside (for the stub fallback)
        self.emu = {}            # function start (or "own") -> instructions emulated
        self.calls = []
        self.events = []                 # calls leaving the function under test
        self.code_lo, self.code_hi = (SCRATCH_CODE, SCRATCH_CODE + cand.length) if cand else (own_lo, own_hi)
        self.heap = HEAP
        uc = self.uc = Uc(UC_ARCH_X86, UC_MODE_32)
        nimp = (len(ctx.import_slots) * 16 + PAGE) & ~(PAGE - 1)
        uc.mem_map(IMPORT_BASE, nimp, UC_PROT_ALL)
        uc.mem_write(IMPORT_BASE, b"\xc3" * nimp)
        uc.mem_map(SCRATCH_CODE, 0x400000, UC_PROT_ALL)
        uc.mem_map(SCRATCH_DATA, 0x400000, UC_PROT_ALL)
        sc = cand or scratch                     # both sides see the same scratch bytes
        if sc:
            uc.mem_write(SCRATCH_CODE, sc.code)
            if sc.data:
                uc.mem_write(SCRATCH_DATA, bytes(sc.data))
        uc.mem_map(TIB, PAGE, UC_PROT_ALL)
        uc.mem_write(TIB, struct.pack("<III", 0xFFFFFFFF, STACK_HI, STACK_LO) + b"\0" * 12 + struct.pack("<I", TIB))
        uc.mem_map(STACK_LO, STACK_HI - STACK_LO, UC_PROT_ALL)
        uc.mem_map(SENTINEL, PAGE, UC_PROT_ALL)
        uc.mem_map(HEAP, HEAP_SIZE, UC_PROT_ALL)        # import-stub allocations (zeroed)
        self.setup_fs()
        # arguments: generated, as if a memory region
        args = b"".join(struct.pack("<I", gen_dword(seed, ARG_SLOT + 4 * i)) for i in range(32))
        uc.mem_write(ESP0, struct.pack("<I", SENTINEL) + args)
        regs = {UC_X86_REG_EAX: 0, UC_X86_REG_EBX: 0x11111111, UC_X86_REG_ECX: 0, UC_X86_REG_EDX: 0,
                UC_X86_REG_ESI: 0x22222222, UC_X86_REG_EDI: 0x33333333, UC_X86_REG_EBP: 0x44444444}
        for k, r in enumerate((UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_EDX)):
            regs[r] = gen_dword(seed, REG_SLOT + 4 * k)
        # ecx (this) and edx: lean on pointers
        regs[UC_X86_REG_ECX] = LAZY_PTR_LO + (h32(base_of(seed), "this") % (LAZY_PTR_SPAN // 16)) * 16 \
            if base_of(seed) % 4 else regs[UC_X86_REG_ECX]
        ORIGIN.setdefault(seed, {}).setdefault(regs[UC_X86_REG_ECX], REG_SLOT + 4)
        for r, v in regs.items():
            uc.reg_write(r, v)
        uc.reg_write(UC_X86_REG_ESP, ESP0)
        self.entry, self.budget = entry, budget
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self.on_unmapped)
        uc.hook_add(UC_HOOK_MEM_PROT, self.on_prot)
        # writes to the stack and the TIB are ignored by on_write: keep them from calling into Python
        for lo, hi in ((0, TIB - 1), (TIB + PAGE, STACK_LO - 1), (STACK_HI, 0xFFFFFFFF)):
            uc.hook_add(UC_HOOK_MEM_WRITE, self.on_write, begin=lo, end=hi)
        uc.hook_add(UC_HOOK_BLOCK, self.on_block)
        self.cmps, self.lastread = [], {}
        self.blocks, self.edges = set(), set()      # own blocks run; (end of previous own block, block)
        if trace and CMP_SITES:
            uc.hook_add(UC_HOOK_CODE, self.on_cmp, begin=own_lo, end=own_hi - 1)
            uc.hook_add(UC_HOOK_MEM_READ, self.on_read)

    def on_read(self, uc, access, addr, size, value, _):
        pc = uc.reg_read(UC_X86_REG_EIP)
        if self.own_lo <= pc < self.own_hi and size in (1, 2, 4):
            try:
                v = int.from_bytes(uc.mem_read(addr, size), "little")
            except UcError:
                return
            self.lastread[(v, size)] = addr
            if size >= 2:                      # al/ax/ah of a wider load: the slot of those bytes
                self.lastread.setdefault(((v >> 8) & 0xFF, 1), addr + 1)
                self.lastread[(v & 0xFF, 1)] = addr
            if size == 4:
                self.lastread[(v & 0xFFFF, 2)] = addr

    def slotify(self, a):
        """a memory address the seed's generator owns (plantable), or None"""
        if a is None:
            return None
        if ESP0 + 4 <= a < ESP0 + 4 + 128:
            return ARG_SLOT + (a - ESP0 - 4)
        if STACK_LO <= a < STACK_HI or TIB <= a < TIB + PAGE or HEAP <= a < HEAP + HEAP_SIZE:
            return None
        if SCRATCH_CODE <= a < SCRATCH_DATA + 0x400000 or any(lo <= a < hi for lo, hi in self.ctx.text):
            return None
        if self.ctx.img_lo <= a < self.ctx.bss_lo:          # initialised image data: never generated, but
            if self.ctx.data_lo <= a and (a & ~3) not in self.ctx.orig.iat:   # writable .data is state a
                return a                                      # branch may depend on (never .rdata: folded consts)
            return None
        return a

    def on_cmp(self, uc, addr, size, _):
        site = CMP_SITES.get(addr)
        if site is None or len(self.cmps) > 400:
            return
        ins = site[0]
        if ins.mnemonic.startswith("repe cmps"):     # inline strcmp/memcmp: [esi] vs [edi], ecx units
            n = uc.reg_read(UC_X86_REG_ECX) * {"b": 1, "w": 2, "d": 4}[ins.mnemonic[-1]]
            if 0 < n <= 256:
                esi, edi = uc.reg_read(UC_X86_REG_ESI), uc.reg_read(UC_X86_REG_EDI)
                try:
                    a, b = bytes(uc.mem_read(esi, n)), bytes(uc.mem_read(edi, n))
                except UcError:
                    return
                self.cmps.append((addr, "cmps", [(a, self.slotify(esi), n), (b, self.slotify(edi), n)], []))
            return
        if site[3] is not None:                    # sub/add/dec chain: as 'cmp loaded, total'
            r, a, tot = site[3]
            v = uc.reg_read(SUBREG[r][0])
            ld = (v + a) & 0xFFFFFFFF
            self.cmps.append((addr, "cmp", [(ld, self.slotify(self.lastread.get((ld, 4))), 4), (tot, None, 4)]))
            return
        ops, shift, bases = [], 0, []
        for op in ins.operands:
            if op.type == capstone.x86.X86_OP_IMM:
                ops.append((op.imm & ((1 << (8 * op.size)) - 1), None, op.size))
            elif op.type == capstone.x86.X86_OP_REG:
                full, sh, msk = SUBREG.get(ins.reg_name(op.reg), (None, 0, 0))
                if full is None:
                    return
                v = (uc.reg_read(full) >> sh) & msk
                sl = self.slotify(self.lastread.get((v, op.size)))
                if sl is None and not shift:               # loaded, then inc/dec/add k before the cmp
                    for d in (1, -1, 2, -2, 4, -4):
                        sl = self.slotify(self.lastread.get(((v - d) & msk, op.size)))
                        if sl is not None:
                            shift = d
                            break
                ops.append((v, sl, op.size))
            elif op.type == capstone.x86.X86_OP_MEM:
                m = op.mem
                if m.segment:
                    return
                def rv(r):
                    if r == 0:
                        return 0
                    return uc.reg_read(SUBREG[ins.reg_name(r)][0])
                ea = (rv(m.base) + rv(m.index) * m.scale + m.disp) & 0xFFFFFFFF
                for r in (m.base, m.index):              # the slot each address register was loaded from
                    if r and ins.reg_name(r) not in ("esp", "ebp"):
                        bs = self.slotify(self.lastread.get((rv(r), 4)))
                        if bs is not None:
                            bases.append(bs)
                try:
                    v = int.from_bytes(uc.mem_read(ea, op.size), "little")
                except UcError:
                    return
                ops.append((v, self.slotify(ea), op.size))
            else:
                return
        if shift and len(ops) == 2 and ins.mnemonic == "cmp" and ops[1][1] is None:
            (v, sl, sz), (w, _, _) = ops                    # as 'cmp loaded, other - k'
            m = (1 << (8 * sz)) - 1
            ops = [((v - shift) & m, sl, sz), ((w - shift) & m, None, sz)]
        self.cmps.append((addr, ins.mnemonic, ops, bases))

    def setup_fs(self):
        uc = self.uc
        gdt = 0x03900000
        uc.mem_map(gdt, PAGE, UC_PROT_ALL)
        def desc(base, limit, access, flags):
            return struct.pack("<HHBBBB", limit & 0xFFFF, base & 0xFFFF, (base >> 16) & 0xFF, access,
                               ((limit >> 16) & 0xF) | (flags << 4), (base >> 24) & 0xFF)
        g = b"\0" * 8 + desc(0, 0xFFFFF, 0x9A, 0xC) + desc(0, 0xFFFFF, 0x92, 0xC) + desc(TIB, 0xFFF, 0x92, 0x4)
        uc.mem_write(gdt, g)
        uc.reg_write(UC_X86_REG_GDTR, (0, gdt, len(g) - 1, 0))
        uc.reg_write(UC_X86_REG_SS, 2 << 3)
        uc.reg_write(UC_X86_REG_DS, 2 << 3)
        uc.reg_write(UC_X86_REG_ES, 2 << 3)
        uc.reg_write(UC_X86_REG_FS, 3 << 3)

    def page_content(self, page):
        ctx = self.ctx
        if ctx.img_lo <= page < ctx.img_hi:            # image pages are mapped on first touch
            content = ctx.blob[page - ctx.img_lo:page - ctx.img_lo + PAGE]
            if page + PAGE > ctx.bss_lo and base_of(self.seed) % 3:   # bss: generated state
                k = max(0, ctx.bss_lo - page)
                content = content[:k] + gen_page(self.seed, page)[k:]
            return overlay(self.seed, page, content)
        return gen_page(self.seed, page)

    def on_unmapped(self, uc, access, addr, size, value, _):
        ctx = self.ctx
        in_img = ctx.img_lo <= addr < ctx.img_hi
        if addr + size > 0x100000000 or (addr < LOW_GUARD and not NULL_TOLERANT):
            self.end = ("fault", "x" if access == UC_MEM_FETCH_UNMAPPED else
                        "r" if access == UC_MEM_READ_UNMAPPED else "w", addr)
            return False
        self.nfault += 1
        if self.nfault > 512:
            self.end = ("overrun",)
            return False
        for page in sorted({addr & ~(PAGE - 1), (addr + size - 1) & ~(PAGE - 1)}):
            text = any(lo <= page < hi for lo, hi in ctx.text)
            try:                                        # code is read+exec: a write to it is a fault
                uc.mem_map(page, PAGE, (UC_PROT_READ | UC_PROT_EXEC) if text else UC_PROT_ALL)
            except UcError:
                continue                                # already mapped (straddling access)
            uc.mem_write(page, self.page_content(page))
        return True

    def halt(self):
        """stop now: emu_stop() alone lets the current block (often generated garbage) finish."""
        self.uc.reg_write(UC_X86_REG_EIP, SENTINEL)
        self.uc.emu_stop()

    def on_prot(self, uc, access, addr, size, value, _):
        self.end = ("fault", "w-code" if access == UC_MEM_WRITE_PROT else "prot", addr)
        return False

    def thunk(self, v):
        """a pointer to a compiler thunk (atexit destructor etc.): the candidate's private code
        symbol, or code just past the original function that is not a function start"""
        if any(lo <= v < hi and hi - lo <= 16 for lo, hi in self.pcode):
            return True
        return self.own_hi <= v < self.own_hi + 0x200 and self.ctx.func_at(v) != v

    def on_write(self, uc, access, addr, size, value, _):
        if STACK_LO <= addr < STACK_HI or TIB <= addr < TIB + PAGE:
            return
        v = value & ((1 << (8 * size)) - 1)
        if size == 4 and STACK_LO <= v < STACK_HI:
            for i in range(4):
                self.writes[addr + i] = "stk"
            return
        if size == 4 and SCRATCH_CODE <= v < SCRATCH_CODE + 0x400000:
            v = v - SCRATCH_CODE + self.own_lo          # pointer into own code -> orig-equivalent
        if size == 4 and self.thunk(v):
            for i in range(4):
                self.writes[addr + i] = "thunk"
            return
        if size == 4 and any(lo <= v < hi for lo, hi in self.pcode):
            for i in range(4):
                self.writes[addr + i] = "private"   # pointer to candidate-only code: no orig counterpart
            return
        for i in range(size):
            self.writes[addr + i] = (v >> (8 * i)) & 0xFF

    def on_block(self, uc, addr, size, _):
        self._prev_blk, self._cur_blk = self._cur_blk, (addr, size)
        k = (addr, size)
        n = INSN_N.get(k)
        if n is None:
            try:
                n = INSN_N[k] = sum(1 for _ in self.ctx.md.disasm_lite(bytes(uc.mem_read(addr, size)), addr))
            except UcError:
                n = 0
        if self.own_lo <= addr < self.own_hi or SCRATCH_CODE <= addr < SCRATCH_CODE + 0x400000:
            f = "own"
        else:
            f = self.ctx.func_at(addr) or (addr & ~0xFFF)
        self.emu[f] = self.emu.get(f, 0) + n
        pb = self._prev_blk
        if pb and self.code_lo <= pb[0] < self.code_hi and not (self.code_lo <= addr < self.code_hi) \
                and addr != SENTINEL:
            if len(self.events) < 200:
                self.log_call(addr, pb)
            self.callee = self.ctx.func_at(addr) or addr
            if self.callee in STUB_FUNCS and self.phantom(addr):
                return
        prev, self.last_blk = self.last_blk, addr
        if self.own_lo <= addr < self.own_hi:
            self.prev_f = None
            self.callee = None
            if not self.is_cand:
                COVER.setdefault(self.own_lo, set()).add(addr)
                self.blocks.add(addr)
                if pb and self.own_lo <= pb[0] < self.own_hi:
                    self.edges.add((pb[0] + pb[1], addr))
            return
        if addr == SENTINEL:
            return
        if IMPORT_BASE <= addr < IMPORT_BASE + 0x100000:
            self.do_import(addr)
            return
        if addr in CRT_STUBS and self.ctx.func_at(addr) == addr:
            self.crt_stub(addr)
            return
        if SCRATCH_CODE <= addr < SCRATCH_CODE + 0x400000:
            self.prev_f = None
            return
        if SCRATCH_DATA <= addr < SCRATCH_DATA + 0x400000:
            self.end = ("unmapped",)                    # a candidate-only callee with no orig address
            self.halt()
            return
        if any(lo <= addr < hi for lo, hi in self.ctx.text):
            if self.ctx.func_at(addr) == addr or self.ctx.after_call(addr) or self.direct_from_prev(addr):
                return
        self.last_blk = self._prev_blk[0] if self._prev_blk else None
        if self.phantom(addr):
            return
        self.end = ("wild", addr)
        self.halt()

    def direct_from_prev(self, addr):
        """was addr reached from the previous block by fall-through or a direct jmp/jcc/call?"""
        pb = self._prev_blk
        if pb is None:
            return False
        pa, psz = pb
        if pa <= addr <= pa + psz:         # fall-through, a restart mid-block after a lazy page map,
            return True                    # or a rep-prefixed string op re-entering itself
        k = (pa, psz)
        li = LAST_INS.get(k) if any(lo <= pa < hi for lo, hi in self.ctx.text) else None
        if li is None:
            try:
                code = bytes(self.uc.mem_read(pa, psz))
            except UcError:
                return False
            li = ("", "")
            for a, sz, mn, op in self.ctx.md.disasm_lite(code, pa):
                li = (mn, op)
            if any(lo <= pa < hi for lo, hi in self.ctx.text):   # original image code never changes
                LAST_INS[k] = li
        mn, op = li
        if not mn or not (mn.startswith("j") or mn == "call"):
            return False
        if mn == "jmp" and "[" in op:   # switch jump table: target inside the same function
            f = self.ctx.func_at(pa)
            return f is not None and self.ctx.func_at(addr) == f
        return op.startswith("0x") and int(op, 16) == addr

    def count_pushes(self, blk, ret):
        """argument bytes pushed before the call that returns to ret. Static: a linear
        disassembly of the calling function, walked back from the call, so it does not depend
        on where the emulator split blocks (lazy page maps restart blocks mid-way)."""
        if self.code_lo <= ret <= self.code_hi:
            start, end = self.code_lo, self.code_hi
        elif self.own_lo <= ret <= self.own_hi:
            start, end = self.own_lo, self.own_hi
        else:
            start = self.ctx.func_at(ret - 1) or blk
            i = bisect.bisect_right(self.ctx.fstarts, start) - 1
            end = self.ctx.fends[i] if i >= 0 and self.ctx.fstarts[i] == start else ret + 0x200
        key = (start, ret)
        if key not in self.ctx.push_cache:
            try:
                code = bytes(self.uc.mem_read(start, ret - start))
            except UcError:
                return 0
            try:
                full = bytes(self.uc.mem_read(start, max(end, ret) - start))
            except UcError:
                full = code
            saves = save_pushes(list(self.ctx.md.disasm(full, start)))
            ins = list(self.ctx.md.disasm(code, start))
            nb = 0
            body = [i for i in ins if i.address + i.size < ret]           # drop the call itself
            seen_esp_copy = False                                        # 'mov r, esp' after it: struct args
            pend_add = None
            for i in reversed(body):
                if i.mnemonic == "mov" and i.op_str.endswith(", esp"):
                    seen_esp_copy = True
                if i.mnemonic == "sub" and i.op_str.startswith("esp, ") and seen_esp_copy:
                    try:
                        nb += int(i.op_str[5:], 0)                       # struct-by-value args: sub esp,N; mov r,esp
                        seen_esp_copy = False
                        continue
                    except ValueError:
                        pass
                if i.mnemonic == "add" and i.op_str.startswith("esp, ") and pend_add is None:
                    try:
                        pend_add = int(i.op_str[5:], 0)                  # cdecl cleanup of an earlier call
                        continue
                    except ValueError:
                        pass
                if i.mnemonic == "call":                                 # an earlier call: its own args cancel
                    tgt = int(i.op_str, 16) if i.op_str.startswith("0x") else None
                    n = pend_add if pend_add is not None else (self.callee_pops(tgt) if tgt else None)
                    if n is None:
                        break
                    nb -= n
                    pend_add = None
                    continue
                if pend_add is not None:                                 # add esp not right after a call
                    break
                if i.mnemonic in ("ret", "jmp") or i.op_str.startswith("esp,") or "fs:" in i.op_str:
                    break
                if i.address in saves:
                    continue
                if i.mnemonic == "push":
                    nb += 4
                elif i.mnemonic == "pop":
                    nb -= 4
            self.ctx.push_cache[key] = max(nb, 0)
        return self.ctx.push_cache[key]

    def callee_pops(self, tgt):
        """bytes a directly called function pops on return (its 'ret N'), None if unknown"""
        c = self.ctx.pops_cache
        if tgt not in c:
            c[tgt] = None
            i = bisect.bisect_right(self.ctx.fstarts, tgt) - 1
            if i >= 0 and self.ctx.fstarts[i] == tgt and any(lo <= tgt < hi for lo, hi in self.ctx.text):
                try:
                    code = bytes(self.uc.mem_read(tgt, min(self.ctx.fends[i] - tgt + 3, 0x4000)))
                except UcError:
                    code = b""
                rets = {(int(x.op_str, 0) if x.op_str else 0) for x in self.ctx.md.disasm(code, tgt) if x.mnemonic == "ret"}
                if len(rets) == 1:
                    c[tgt] = rets.pop()
        return c[tgt]

    def log_call(self, addr, pb):
        uc = self.uc
        esp = uc.reg_read(UC_X86_REG_ESP)
        def norm(v):
            return "stk" if STACK_LO <= v < STACK_HI else "thunk" if self.thunk(v) else v
        try:
            ret, = struct.unpack("<I", uc.mem_read(esp, 4))
            if not (pb[0] < ret <= pb[0] + pb[1]):  # not a call from that block: a tail jump
                self.events.append((self.ctx.import_slots.get(addr, addr), "jmp", (), None))
                return
            nb = min(self.count_pushes(pb[0], ret), 64)
            args = struct.unpack("<%dI" % (nb // 4), uc.mem_read(esp + 4, nb)) if nb else ()
        except UcError:
            return
        tgt = self.ctx.import_slots.get(addr, addr)
        self.events.append((tgt, norm(uc.reg_read(UC_X86_REG_ECX)), tuple(norm(a) for a in args),
                            self.call_slot(ret, esp)))

    def call_slot(self, ret, esp):
        """for an indirect call through memory, the slot address it read the target from."""
        uc = self.uc
        try:
            code = bytes(uc.mem_read(ret - 7, 7))
        except UcError:
            return None
        md = self.ctx.mdd
        for k in range(7):
            ins = list(md.disasm(code[k:], ret - 7 + k))
            if len(ins) == 1 and ins[0].mnemonic == "call" and ins[0].address + ins[0].size == ret:
                ops = ins[0].operands
                if ops and ops[0].type == capstone.x86.X86_OP_MEM:
                    m = ops[0].mem
                    def rv(r):
                        if r == 0:
                            return 0
                        v = uc.reg_read(REGMAP[ins[0].reg_name(r)])
                        return v + 4 if ins[0].reg_name(r) == "esp" else v   # esp before the call
                    return (rv(m.base) + rv(m.index) * m.scale + m.disp) & 0xFFFFFFFF
                return None
        return None

    def is_code(self, a):
        return (self.own_lo <= a < self.own_hi or SCRATCH_CODE <= a < SCRATCH_CODE + 0x400000
                or any(lo <= a < hi for lo, hi in self.ctx.text))

    def phantom(self, addr):
        """A call into generated memory (a forged vtable slot): return a generated eax, with
        the callee's stack cleanup taken from the call site."""
        uc = self.uc
        esp = uc.reg_read(UC_X86_REG_ESP)
        try:
            ret, = struct.unpack("<I", uc.mem_read(esp, 4))
            pre = bytes(uc.mem_read(ret - 7, 7))
            post = bytes(uc.mem_read(ret, 3))
        except UcError:
            return False
        if not self.is_code(ret) or self.last_blk is None or not (self.last_blk < ret <= self.last_blk + 0x400):
            return False
        if not (pre[2] == 0xE8 or pre[5] == 0xFF or pre[4] == 0xFF or pre[1] == 0xFF or pre[3] == 0xFF):
            return False
        self.nphantom += 1
        if self.nphantom > 2048:                 # runaway loops end in the timeout anyway
            return False
        nb = 0
        if not (post[0] in (0x83, 0x81) and post[1] == 0xC4):       # no 'add esp' after: callee cleans
            nb = self.count_pushes(self.last_blk, ret)
        eax = gen_dword(self.seed, 0x7D000000 + 8 * self.nphantom)
        edx = gen_dword(self.seed, 0x7D000004 + 8 * self.nphantom)
        slot = 0x7D000000 + 8 * self.nphantom      # plantable: a guided seed can choose the return
        for sz, m in ((4, 0xFFFFFFFF), (2, 0xFFFF), (1, 0xFF)):
            self.lastread[(eax & m, sz)] = slot
        self.calls.append(addr)
        uc.reg_write(UC_X86_REG_EAX, eax)
        uc.reg_write(UC_X86_REG_EDX, edx)
        uc.reg_write(UC_X86_REG_ESP, esp + 4 + nb)
        uc.reg_write(UC_X86_REG_EIP, ret)
        return True

    def crt_stub(self, addr):
        """CRT heap entry points (cdecl): emulating the real heap code over generated memory
        is slow and says nothing about the function under test. Both sides call the same address."""
        uc = self.uc
        esp = uc.reg_read(UC_X86_REG_ESP)
        ret, arg = struct.unpack("<II", uc.mem_read(esp, 8))
        if CRT_STUBS[addr] == "alloc":
            n = max(16, min(arg, 0x100000))
            if self.heap + n > HEAP + HEAP_SIZE:
                rv = 0
            else:
                rv, self.heap = self.heap, self.heap + ((n + 15) & ~15)
            uc.reg_write(UC_X86_REG_EAX, rv)
        uc.reg_write(UC_X86_REG_ESP, esp + 4)
        uc.reg_write(UC_X86_REG_EIP, ret)

    def do_import(self, addr):
        uc = self.uc
        name = self.ctx.import_slots.get(addr, "?!?")      # not an import: a jump into nowhere, ends the run (42C2A0)
        short = name.split("!", 1)[1]
        stub = IMPORT_STUBS.get(short)
        if short in ("ExitProcess", "exit", "_exit", "abort"):   # a compared end state, not a cut-off
            esp = uc.reg_read(UC_X86_REG_ESP)
            code = struct.unpack("<I", uc.mem_read(esp + 4, 4))[0] if short != "abort" else None
            self.end = ("exit", code)
            self.halt()
            return
        if not stub:
            self.end = ("import", name)
            self.halt()
            return
        nb, rv = stub
        esp = uc.reg_read(UC_X86_REG_ESP)
        args = struct.unpack("<%dI" % (nb // 4), uc.mem_read(esp + 4, nb)) if nb else ()
        if rv == "alloc":
            n = (args[-1] if short != "HeapReAlloc" else args[-1]) if args else 16
            if short in ("VirtualAlloc",):
                n = args[1]
            if short in ("GlobalAlloc", "LocalAlloc"):
                n = args[1]
            n = max(16, min(n, 0x100000))
            if self.heap + n > HEAP + HEAP_SIZE:
                rv = 0                                   # arena exhausted: allocation fails
            else:
                rv = self.heap
                self.heap += (n + 15) & ~15
        elif rv in ("inc", "dec"):
            cur, = struct.unpack("<I", uc.mem_read(args[0], 4))
            cur = (cur + (1 if rv == "inc" else -1)) & 0xFFFFFFFF
            uc.mem_write(args[0], struct.pack("<I", cur))
            rv = cur
        uc.reg_write(UC_X86_REG_EAX, rv)
        # 'ret nb' is emulated by the slot's ret plus an esp fix-up: move the return address
        if nb:
            ret = uc.mem_read(esp, 4)
            uc.mem_write(esp + nb, bytes(ret))
            uc.reg_write(UC_X86_REG_ESP, esp + nb)

    def go(self, ret):
        uc = self.uc
        try:
            uc.emu_start(self.entry, SENTINEL, count=self.budget)
        except UcError as e:
            if self.end is None:
                self.end = ("error", str(e))
        pc = uc.reg_read(UC_X86_REG_EIP)
        if self.end is None:
            self.end = ("ret",) if pc == SENTINEL else ("timeout",)
        out = dict(end=self.end, callee=self.callee)
        if self.end[0] == "ret":
            eax, edx = uc.reg_read(UC_X86_REG_EAX), uc.reg_read(UC_X86_REG_EDX)
            if ret in ("eax", "unknown"):
                out["eax"] = eax
            elif ret == "al":
                out["al"] = eax & 0xFF
            elif ret == "ax":
                out["ax"] = eax & 0xFFFF
            elif ret == "edx:eax":
                out["edx:eax"] = (edx, eax)
            elif ret == "st0":
                top = (uc.reg_read(UC_X86_REG_FPSW) >> 11) & 7
                out["st0"] = uc.reg_read(UC_X86_REG_FP0 + top)     # FP0..7 are physical slots: st0 is slot `top`
                out["fptop"] = top
            for k, r in (("esp", UC_X86_REG_ESP), ("ebx", UC_X86_REG_EBX), ("esi", UC_X86_REG_ESI),
                         ("edi", UC_X86_REG_EDI), ("ebp", UC_X86_REG_EBP)):
                out[k] = uc.reg_read(r)
            for k in ("eax", "ebx", "esi", "edi", "ebp"):     # own-code pointers: orig-equivalent
                v = out.get(k)
                if isinstance(v, int) and SCRATCH_CODE <= v < SCRATCH_CODE + 0x400000:
                    out[k] = v - SCRATCH_CODE + self.own_lo
            for k in ("eax", "edx:eax"):
                if k in out and isinstance(out[k], int) and STACK_LO <= out[k] < STACK_HI:
                    out[k] = "stk"
        out["mem"] = self.writes
        out["calls"] = self.calls
        out["events"] = self.events
        return out

# ---------------------------------------------------------------- comparison

LIMIT_ENDS = ("timeout", "overrun", "unmapped", "wild")  # budget cut-off or input-model failure (jump through garbage): inconclusive


def first_diff(a, b):
    if a["end"][0] in LIMIT_ENDS and b["end"][0] in LIMIT_ENDS:
        return None
    if b["end"][0] == "unmapped":                  # cand left for a callee we cannot place
        return None
    if "wild" in (a["end"][0], b["end"][0]):       # jumped through garbage (e.g. uninitialised stack): input-model failure
        return None
    if a["end"] != b["end"]:
        return "end: orig %s vs cand %s" % (fmt_end(a["end"]), fmt_end(b["end"]))
    for k in ("eax", "al", "ax", "edx:eax", "st0", "fptop", "esp", "ebx", "esi", "edi", "ebp"):
        if a.get(k) != b.get(k):
            return "%s: orig %s vs cand %s" % (k, hx(a.get(k)), hx(b.get(k)))
    if a.get("calls") != b.get("calls"):
        return "phantom calls: orig %s vs cand %s" % ([hex(x) for x in a["calls"][:4]], [hex(x) for x in b["calls"][:4]])
    ma, mb = a["mem"], b["mem"]
    if ma != mb:
        keys = sorted(set(ma) | set(mb))
        bad = [k for k in keys if ma.get(k) != mb.get(k)]
        if any("private" in (ma.get(k), mb.get(k)) for k in bad):
            return None                            # cand stored a pointer to candidate-only code: not comparable
        k = bad[0]
        return "mem: %d byte(s) differ, first %#x: orig %s vs cand %s" % (len(bad), k, hx(ma.get(k)), hx(mb.get(k)))
    return None


class Sym:
    """C-style names for addresses and values of one seed: this->m_10->m_4, g_saver, &g_x+0x8."""
    def __init__(self, ctx, seed):
        self.ctx, self.seed = ctx, seed
        org = ORIGIN.get(seed, {})
        self.org = org
        self.bases = sorted(org)
        g = ctx.global_names()
        self.gva = [a for a, _, _ in g]
        self.g = g

    def glob(self, a):
        i = bisect.bisect_right(self.gva, a) - 1
        if i >= 0:
            va, size, name = self.g[i]
            if a - va < max(size, 1) or a - va < 0x100:  # inside, or just past (struct tail)
                return name if a == va else "%s+0x%X" % (name, a - va)
        return None

    def lvalue(self, a, depth=0):
        if ARG_SLOT <= a < ARG_SLOT + 128:
            return "arg%d" % ((a - ARG_SLOT) // 4 + 1)
        if REG_SLOT <= a < REG_SLOT + 12:
            return ("eax0", "this", "edx0")[(a - REG_SLOT) // 4]
        if ESP0 + 4 <= a < ESP0 + 4 + 128:
            return "arg%d" % ((a - ESP0 - 4) // 4 + 1)
        if STACK_LO <= a < STACK_HI:
            return "stack"
        if a < 0x1000:
            return "NULL->m_%X" % a
        if self.ctx.img_lo <= a < self.ctx.img_hi:
            return self.glob(a) or "g_%08X" % a
        if SCRATCH_DATA <= a < SCRATCH_DATA + 0x400000:
            return "cand_private+0x%X" % (a - SCRATCH_DATA)
        if depth < 6:
            i = bisect.bisect_right(self.bases, a) - 1
            if i >= 0 and a - self.bases[i] < 0x800:
                b = self.bases[i]
                return "%s->m_%X" % (self.value(b, depth + 1), a - b)
        return "[%#x]" % a

    def value(self, v, depth=0):
        if not isinstance(v, int):
            return str(v)
        if v in self.org and depth < 6:
            return self.lvalue(self.org[v], depth + 1)
        if self.ctx.img_lo <= v < self.ctx.img_hi:
            n = self.glob(v)
            return "&" + n if n else "%#x" % v
        if LAZY_PTR_LO <= v < LAZY_PTR_LO + LAZY_PTR_SPAN:
            return "&" + self.lvalue(v, depth)
        return "%#x" % v if v > 9 else str(v)

    def call(self, ev):
        tgt, ecx, args = ev[:3]
        slot = ev[3] if len(ev) > 3 else None
        if isinstance(tgt, str):
            t = tgt
        elif self.glob(tgt):
            t = self.glob(tgt)
        elif slot is not None:
            t = "(*%s)" % self.lvalue(slot)
        else:
            t = "(*%s)" % self.value(tgt)
        if ecx == "jmp":
            return "jmp %s" % t
        return "%s(ecx=%s; %s)" % (t, self.value(ecx), ", ".join(self.value(a) for a in args))


WRITES = ("mov", "lea", "xor", "add", "sub", "and", "or", "inc", "dec", "pop", "imul", "shl", "shr",
          "sar", "neg", "not", "movsx", "movzx", "sbb", "adc", "xchg", "cdq", "setne", "sete")


def save_pushes(ins):
    """addresses of register-save pushes: a push of a callee-saved register the function pops,
    made before the register is first written. Works when the scheduler interleaves the
    prologue with other code."""
    epi = {i.op_str for i in ins if i.mnemonic == "pop" and i.op_str in ("ebx", "esi", "edi", "ebp", "ecx", "eax", "edx")}
    if not epi:                       # body cut before the epilogue: assume the usual saves
        epi = {"ebx", "esi", "edi", "ebp"}
    saves, written = set(), set()
    for i in ins:
        r = i.op_str.split(",")[0].strip()
        if i.mnemonic == "push" and r in epi and r not in written and r not in {x for x in written}:
            saves.add(i.address)
            written.add(r)            # only its first push is the save
            continue
        if i.mnemonic in WRITES and r in epi:
            written.add(r)
        if i.mnemonic == "call":      # past the first call the prologue is over
            break
    return saves


def explain(ctx, seed, o, c, limit=4):
    """source-level hints for a differing seed: first divergent call, then differing writes."""
    sy = Sym(ctx, seed)
    out = []
    eo, ec = o.get("events", []), c.get("events", [])
    for i in range(max(len(eo), len(ec))):
        a = eo[i] if i < len(eo) else None
        b = ec[i] if i < len(ec) else None
        if a is None or b is None or a[0] != b[0] or a[2] != b[2]:
            out.append("call #%d: orig %s | cand %s" % (i + 1, sy.call(a) if a else "(no call)", sy.call(b) if b else "(no call)"))
            break
    else:
        for i, (a, b) in enumerate(zip(eo, ec)):
            if a[1] != b[1]:
                out.append("call #%d ecx (if thiscall): orig %s | cand %s" % (i + 1, sy.value(a[1]), sy.value(b[1])))
                break
    ma, mb = o["mem"], c["mem"]
    dws = sorted({k & ~3 for k in set(ma) | set(mb) if ma.get(k) != mb.get(k)})
    def dword(m, a):
        bs = [m.get(a + i) for i in range(4)]
        if all(x is None for x in bs):
            return "(not written)"
        if any(isinstance(x, str) for x in bs):
            return "stack address"
        return sy.value(sum((x or 0) << (8 * i) for i, x in enumerate(bs)))
    for a in dws[:limit - len(out)]:
        out.append("write %s: orig %s | cand %s" % (sy.lvalue(a), dword(ma, a), dword(mb, a)))
    if len(dws) > limit - len(out) + 1:
        out.append("... %d differing dwords in all" % len(dws))
    return out


def fmt_end(e):
    return " ".join(hx(x) for x in e)


def hx(v):
    if isinstance(v, int):
        return "%#x" % v
    if isinstance(v, tuple):
        return "(" + ",".join(hx(x) for x in v) + ")"
    return str(v)


def covered(ctx, row, cover_blocks):
    """instructions of the orig function inside executed blocks."""
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    code = ctx.orig.read(row["va"], row["size"])
    insns = [(i.address, i.mnemonic) for i in md.disasm(code, row["va"])]
    if not insns:
        return 0.0, 0
    starts = sorted(cover_blocks)
    # walk: an instruction is covered if a covered block starts at or before it with no
    # control transfer in between
    cov = 0
    live = False
    blockset = set(starts)
    for a, m in insns:
        if a in blockset:
            live = True
        if live:
            cov += 1
        if m.startswith("j") or m in ("ret", "retn", "call", "int3", "hlt") or m.startswith("ret"):
            live = False
    return cov / len(insns), len(insns)


def end_key(e):
    """coarse stop reason for stats: kind plus import name / fault type"""
    if e[0] == "import":
        return "import:" + str(e[1])
    if e[0] == "fault":
        return "fault:" + str(e[1])
    return e[0]


def finish(ctx, row, cand, seeds, min_cov, diff, nret, ends, t0):
    cov, n = covered(ctx, row, COVER.pop(row["va"], set()))
    res = dict(name=row["name"], va="%08X" % row["va"], size=row["size"], ret=cand.ret,
               coverage=round(cov, 3), insns=n, returns=nret, seeds=seeds, ends=ends, warn=cand.warn,
               secs=round(time.time() - t0, 2))
    if diff:
        res.update(verdict="DIFF", seed=diff[0], why=diff[1])
    elif cov < min_cov or nret == 0:
        stop = max((kv for kv in ends.items() if kv[0] != "ret"), key=lambda kv: kv[1], default=("-", 0))
        res.update(verdict="UNTESTED", stop=stop[0],
                   why="coverage %.0f%%, %d/%d seeds returned, top stop %s x%d" % (100 * cov, nret, seeds, stop[0], stop[1]))
    else:
        res.update(verdict="EQUIV")
    return res


COVER = {}
SHOW = False
STUB_FUNCS = set()       # callees replaced by a phantom return (fallback when they defeat the input model)
SUBREG = {}
for _r, _c in (("eax", UC_X86_REG_EAX), ("ebx", UC_X86_REG_EBX), ("ecx", UC_X86_REG_ECX), ("edx", UC_X86_REG_EDX)):
    SUBREG[_r] = (_c, 0, 0xFFFFFFFF)
    SUBREG[_r[1:]] = (_c, 0, 0xFFFF)
    SUBREG[_r[1] + "l"] = (_c, 0, 0xFF)
    SUBREG[_r[1] + "h"] = (_c, 8, 0xFF)
for _r, _c in (("esi", UC_X86_REG_ESI), ("edi", UC_X86_REG_EDI), ("ebp", UC_X86_REG_EBP), ("esp", UC_X86_REG_ESP)):
    SUBREG[_r] = (_c, 0, 0xFFFFFFFF)
    SUBREG[_r[1:]] = (_c, 0, 0xFFFF)
REGMAP = {"eax": UC_X86_REG_EAX, "ebx": UC_X86_REG_EBX, "ecx": UC_X86_REG_ECX, "edx": UC_X86_REG_EDX,
          "esi": UC_X86_REG_ESI, "edi": UC_X86_REG_EDI, "ebp": UC_X86_REG_EBP, "esp": UC_X86_REG_ESP}


LAST_INS = {}   # (block addr, size) in the original .text -> (mnemonic, op_str) of its last insn
INSN_N = {}              # (block addr, size) -> instruction count (cleared per function)
CRT_STUBS = {0x007108E0: "free", 0x00711590: "free",      # operator delete, free
             0x007108F0: "alloc", 0x00714E80: "alloc"}    # operator new, _nh_malloc
GUIDE_ROUNDS, GUIDE_PER_ROUND = 2, 32
GUIDE_SEEN = set()       # (site, slot, value) planted already for this function
WHY = {}                 # guided seed -> [(cmp site, slot, planted value, size)], parent's plants first


NOFLAGS = {"mov", "lea", "push", "movzx", "movsx", "nop"}


def cmp_sites(ctx, row):
    """cmp/test instructions that feed a conditional jump in the orig function"""
    CMP_SITES.clear()
    ins = list(ctx.mdd.disasm(ctx.orig.read(row["va"], row["size"]), row["va"]))
    acc = {}                       # reg -> sum already subtracted since it was loaded (switch chains)
    SWITCH_N.clear()
    pos = {x.address: k for k, x in enumerate(ins)}
    for p, j, n in zip(ins, ins[1:], ins[2:] + [None]):
        if p.mnemonic == "cmp" and j.mnemonic in ("ja", "jae") and n is not None and n.mnemonic == "jmp" \
                and "*4" in n.op_str:
            try:
                SWITCH_N[p.address] = min(int(p.op_str.split(",")[1], 0) - (j.mnemonic == "jae"), 63)
            except (ValueError, IndexError):
                pass
        r = p.op_str.split(",")[0].strip()
        k = None
        if p.mnemonic in ("sub", "add") and r in SUBREG and SUBREG[r][2] == 0xFFFFFFFF:
            try:
                k = int(p.op_str.split(",")[1], 0)
            except (ValueError, IndexError):
                k = None
            if k is not None and p.mnemonic == "add":
                k = -k
        elif p.mnemonic == "dec" and r in SUBREG:
            k = 1
        elif p.mnemonic == "inc" and r in SUBREG:
            k = -1
        cj = j.mnemonic.startswith("j") and j.mnemonic != "jmp" and j.op_str.startswith("0x")
        if p.mnemonic in ("cmp", "test", "and", "repe cmpsb", "repe cmpsd", "repe cmpsw") and cj:
            CMP_SITES[p.address] = (p, j.address + j.size, int(j.op_str, 16), None)
        elif k is not None and cj:
            a = acc.get(r, 0)
            CMP_SITES[p.address] = (p, j.address + j.size, int(j.op_str, 16), (r, a, (a + k) & 0xFFFFFFFF))
        if p.mnemonic in NOFLAGS and cj:          # cmp; mov; mov; jcc (VC5 schedules loads in between)
            back = pos[p.address]
            while back > 0 and ins[back].mnemonic in NOFLAGS and back > pos[p.address] - 6:
                back -= 1
            q = ins[back]
            if q.mnemonic in ("cmp", "test", "and", "repe cmpsb", "repe cmpsd", "repe cmpsw") \
                    and q.address not in CMP_SITES:
                CMP_SITES[q.address] = (q, j.address + j.size, int(j.op_str, 16), None)
        if k is not None:
            acc[r] = (acc.get(r, 0) + k) & 0xFFFFFFFF
        elif not (p.mnemonic.startswith("j") or p.mnemonic in ("cmp", "test")):
            for reg in list(acc):
                if reg == r or p.mnemonic == "call":
                    acc.pop(reg)


def child_seed(s, addr, sa, v, sz):
    """a new seed: seed s plus the value v planted at slot sa (for the compare at addr)"""
    g = 1000000 + len(BASE)
    BASE[g] = base_of(s)
    pl = dict(PLANT.get(s, {}))
    for i in range(sz):
        pl[sa + i] = v[i] if isinstance(v, bytes) else (v >> (8 * i)) & 0xFF
    PLANT[g] = pl
    WHY[g] = WHY.get(s, []) + [(addr, sa, v, sz)]
    return g


def repair_seeds(runs_cmps, cap):
    """a plant can move what an earlier compare reads (a planted pointer feeds both): replant
    the earlier compares' values at their new slots so the child keeps its parent's path"""
    out = []
    for g, cmps in runs_cmps:
        w = WHY.get(g, [])
        first = {}
        for addr, mn, ops, *_ in cmps:
            first.setdefault(addr, ops)
        for site, sa, v, sz in w[:-1]:
            ops = first.get(site)
            if not ops or len(ops) != 2 or any(o[1] == sa for o in ops):
                continue
            ns = next((o[1] for o in ops if o[1] is not None), None)
            key = ("repair", g, site)
            if ns is None or key in GUIDE_SEEN:
                continue
            GUIDE_SEEN.add(key)
            out.append(child_seed(g, site, ns, v, sz))
            break                                  # one repair per child per round
        if len(out) >= cap:
            break
    return out


def guided_seeds(row, traces, cap, done=None, edges=None):
    """new seeds that copy a seed which reached a half-explored branch, with the compared slot
    planted with the value it is compared against (and +-1; 0/1 for a zero test).
    With done/edges (the sweep): a site is open while one of its two jump edges is unreached."""
    blocks = COVER.get(row["va"], set())
    open_sites = {a for a, (p, ft, tgt, _) in CMP_SITES.items() if ft not in blocks or tgt not in blocks}
    if done is not None:                     # plus: both blocks run, but not from this jump
        open_sites |= {a for a, (p, ft, tgt, _) in CMP_SITES.items()
                       if any(e in edges and e not in done for e in ((ft, ft), (ft, tgt)))}
    open_sites |= set(SWITCH_N)              # a table's targets: plant every case once
    out, seen = [], GUIDE_SEEN

    def plant(s, addr, sa, v, sz):
        out.append(child_seed(s, addr, sa, v, sz))
        return len(out) >= cap

    for s, cmps in traces:
        for addr, mn, ops, *rest in cmps:
            if addr not in open_sites or len(ops) != 2:
                continue
            if done is not None:                 # sweep only: the object the compared field lives in
                for bs in (rest[0] if rest else []):     # gets a pointer of its own (it may alias
                    key = ("fresh", addr, bs)            # another object, e.g. two null pointers)
                    if key in seen or not any(o[1] is not None for o in ops):
                        continue
                    seen.add(key)
                    fresh = LAZY_PTR_LO + (h32("fresh", base_of(s), bs) % (LAZY_PTR_SPAN // 16)) * 16
                    if plant(s, addr, bs, fresh, 4):
                        return out
            (va, sa, sz), (vb, sb, _) = ops
            if sa is None and sb is not None:
                (va, sa, sz), (vb, sb, _) = (vb, sb, sz), (va, sa, sz)
            if sa is None:
                continue
            msk = (1 << (8 * sz)) - 1
            if mn == "cmps":                     # make the buffers equal, or differ in the first byte
                v = vb if va != vb else bytes([va[0] ^ 1]) + va[1:]
                key = (addr, sa, v)
                if key not in seen:
                    seen.add(key)
                    if plant(s, addr, sa, v, sz):
                        return out
                continue
            if addr in SWITCH_N:
                vals = tuple(range(0, SWITCH_N[addr] + 1)) + ((vb + 1) & msk,)
            elif mn in ("test", "and"):
                vals = (0, 1) if va == vb else (vb, 0)
            else:
                vals = (vb, (vb + 1) & msk, (vb - 1) & msk)
            for v in vals:
                key = (addr, v) if addr in SWITCH_N else (addr, sa, v)
                if v == va or key in seen:
                    continue
                seen.add(key)
                if plant(s, addr, sa, v, sz):
                    return out
    return out


# ---------------------------------------------------------------- branch sweep + saved seed suite
#
# The sweep runs the ORIGINAL function alone (no candidate needed): random seeds, then guided
# rounds (guided_seeds) until every conditional-jump direction and jump-table case is reached or
# two rounds in a row add nothing. A greedy cover keeps the fewest seeds that still reach every
# block and edge reached, and saves them as the function's suite (equiv_suite/<VA>.json, shared
# by match/ and every match_eval_* copy). check_once replays the suite after its random seeds.
# A suite is keyed by the function bytes and the input generator's source: when either changes it
# is ignored and swept again.

SWEEP_RAND, SWEEP_BUDGET, SWEEP_PER_ROUND, SWEEP_ROUNDS = 64, 600, 64, 16
SWEEP_VERSION = 1                    # bump when the sweep finds more: saved suites are then swept again
SWEEP_SECS = 30.0                    # guided rounds stop past this (the random phase always runs)
AUTO_SWEEP = True                    # check: sweep a function that has no (valid) suite yet
RESWEEP = False


def suite_dir():
    d = os.environ.get("U9_EQUIV_SUITE")
    if d:
        return d
    m = os.path.join(HERE, "tests")
    return os.path.join(m if os.path.isdir(m) else HERE, "equiv_suite")


def suite_key(ctx, row):
    import inspect
    src = "".join(inspect.getsource(f) for f in (_mix, gen_page, build_dict, Run.__init__))
    return hashlib.blake2b(ctx.orig.read(row["va"], row["size"]) + src.encode() + b"%d" % SWEEP_VERSION,
                           digest_size=8).hexdigest()


def branch_edges(ctx, row):
    """{(end of the jump insn, successor): (jump address, label)}: both directions of every
    conditional jump inside the function and every target of its jump tables"""
    lo, hi = row["va"], row["va"] + row["size"]
    ins = list(ctx.mdd.disasm(ctx.orig.read(lo, row["size"]), lo))
    tables = {}
    for i in ins:
        if i.mnemonic == "jmp" and "*4" in i.op_str:
            m = re.search(r"(0x[0-9a-f]+)\]", i.op_str)
            if m:
                tables[i.address] = int(m.group(1), 16)
    stop = min([t for t in tables.values() if lo <= t < hi] or [hi])     # tables sit after the code
    E = {}
    for i in ins:
        if i.address >= stop:
            break
        end, m = i.address + i.size, i.mnemonic
        if m.startswith("j") and m != "jmp" and i.op_str.startswith("0x"):
            t = int(i.op_str, 16)
            if lo <= t < hi and t != end:
                E[(end, end)] = (i.address, m + " not taken")
                E[(end, t)] = (i.address, m + " taken")
        elif i.address in tables:
            tb, seen = tables[i.address], set()
            for k in range(256):
                try:
                    t, = struct.unpack("<I", ctx.orig.read(tb + 4 * k, 4))
                except Exception:
                    break
                if not lo <= t < stop:
                    break
                if t not in seen:
                    seen.add(t)
                    E[(end, t)] = (i.address, "case %d" % k)
    return E


def describe(ctx, g):
    sy = Sym(ctx, g)
    return "; ".join("%s=%s" % (sy.lvalue(sa), hx(v)) for _, sa, v, _ in WHY.get(g, []))


def sweep(ctx, row, verbose=False):
    """branch sweep of the original function; returns the suite dict (not yet saved)"""
    t0 = time.time()
    lo, hi = row["va"], row["va"] + row["size"]
    BASE.clear(); PLANT.clear(); GUIDE_SEEN.clear(); INSN_N.clear(); WHY.clear()
    COVER.pop(lo, None)
    build_dict(ctx, row)
    cmp_sites(ctx, row)
    E = branch_edges(ctx, row)
    runs, traces = {}, []

    def one(s):
        r = Run(ctx, s, lo, lo, hi, trace=True)
        o = r.go("eax")
        runs[s] = (frozenset(r.blocks), frozenset(e for e in r.edges if e in E), o["end"][0])
        traces.append((s, r.cmps))

    def reached():
        b, e = set(), set()
        for bl, ed, _ in runs.values():
            b |= bl
            e |= ed
        return b, e

    for s in range(SWEEP_RAND):
        one(s)
    rounds = stale = 0
    last = []
    capped = False
    while rounds < SWEEP_ROUNDS and len(runs) < SWEEP_BUDGET:
        if time.time() - t0 > SWEEP_SECS:
            capped = True
            break
        b0, e0 = reached()
        if len(e0) == len(E):
            break
        room = SWEEP_BUDGET - len(runs)
        new = repair_seeds(last, min(SWEEP_PER_ROUND // 2, room))
        new += guided_seeds(row, traces[::-1], min(SWEEP_PER_ROUND, room) - len(new), done=e0, edges=E)
        if not new:
            break
        rounds += 1
        for g in new:
            one(g)
        last = traces[-len(new):]
        b1, e1 = reached()
        if verbose:
            print("  round %d: +%d seeds, edges %d -> %d of %d, blocks %d -> %d" % (
                rounds, len(new), len(e0), len(e1), len(E), len(b0), len(b1)))
        stale = stale + 1 if (len(b1), len(e1)) == (len(b0), len(e0)) else 0
        if stale >= 2:
            break
    blocks, edges = reached()
    # greedy cover: fewest seeds reaching every block and edge reached; prefer seeds that return
    need, chosen = {("b", x) for x in blocks} | {("e", x) for x in edges}, []
    while need:
        def gain(s):
            bl, ed, end = runs[s]
            return len(need & ({("b", x) for x in bl} | {("e", x) for x in ed}))
        s = max(runs, key=lambda s: (gain(s), runs[s][2] in ("ret", "exit"), -s))
        if gain(s) == 0:
            break
        bl, ed, _ = runs[s]
        need -= {("b", x) for x in bl} | {("e", x) for x in ed}
        chosen.append(s)
    cov, n = covered(ctx, row, set(blocks))
    COVER.pop(lo, None)
    # what is left, and why: was the jump reached, and did it compare a generated input?
    cmp_at = {}
    for s, cmps in traces:
        for addr, mn, ops, *_ in cmps:
            cmp_at.setdefault(CMP_SITES[addr][1], []).append(any(o[1] is not None for o in ops))
    reached_jumps = {e[0] for e in edges}
    open_ = []
    for e, (ja, label) in sorted(E.items(), key=lambda kv: kv[1][0]):
        if e in edges:
            continue
        if e[0] not in reached_jumps:
            why = "jump never reached"
        else:
            seen = cmp_at.get(e[0])
            why = "compares no input slot (computed, callee result or image data)" if seen and not any(seen) \
                else ("other direction only; plants did not flip it" if seen else "other direction only; no cmp traced")
        open_.append(dict(jump="%08X" % ja, edge=label, to="%08X" % e[1], why=why))
    ends = {}
    for _, _, end in runs.values():
        ends[end] = ends.get(end, 0) + 1
    seeds = []
    for s in chosen:
        seeds.append(dict(base=base_of(s), plant={"%08X" % a: v for a, v in sorted(PLANT.get(s, {}).items())},
                          end=runs[s][2], inputs=describe(ctx, s)))
    return dict(name=row["name"], va="%08X" % lo, size=row["size"], key=suite_key(ctx, row),
                edges=len(E), edges_hit=len(edges), coverage=round(cov, 3), insns=n, runs=len(runs),
                rounds=rounds, capped=capped, ends=ends, secs=round(time.time() - t0, 2), seeds=seeds, open=open_)


def suite_path(row):
    return os.path.join(suite_dir(), "%08X.json" % row["va"])


def load_suite(ctx, row):
    try:
        su = json.load(open(suite_path(row)))
    except (OSError, ValueError):
        return None
    return su if su.get("key") == suite_key(ctx, row) else None


def save_suite(row, su):
    d = suite_dir()
    os.makedirs(d, exist_ok=True)
    tmp = suite_path(row) + ".%d.tmp" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(su, f, indent=1)
    os.replace(tmp, suite_path(row))          # parallel workers may sweep the same function


def ensure_suite(ctx, row):
    su = None if RESWEEP else load_suite(ctx, row)
    if su is None and (AUTO_SWEEP or RESWEEP):
        su = sweep(ctx, row)
        save_suite(row, su)
    return su


def sweep_line(su):
    return "SWEEP    %-40s %s %4d B  edges %d/%d  cov %s  runs %d  suite %d seeds  %ss" % (
        su["name"][:40], su["va"], su["size"], su["edges_hit"], su["edges"], su["coverage"],
        su["runs"], len(su["seeds"]), su["secs"]) + ("  (time cap)" if su.get("capped") else "")


def check_all(ctx, row, seeds, min_cov, verbose):
    """run check_once; when most seeds die inside one callee (it faults or runs wild on generated
    memory), rerun with that callee stubbed: the call and its arguments are still compared, its
    effects are not. Kept only if it tests more."""
    STUB_FUNCS.clear()
    t0 = time.time()
    suite = ensure_suite(ctx, row)
    tsw = time.time() - t0
    res = check_once(ctx, row, seeds, min_cov, verbose, suite)
    for _ in range(2):
        died = res.pop("died", {})
        if res.get("verdict") != "UNTESTED" or not died:
            break
        f, n = max(died.items(), key=lambda kv: kv[1])
        if n * 4 < res["seeds"] or f in STUB_FUNCS:
            break
        STUB_FUNCS.add(f)
        r2 = check_once(ctx, row, seeds, min_cov, verbose, suite)
        r2["secs"] = round(r2["secs"] + res["secs"], 2)
        if r2["verdict"] == "UNTESTED" and r2["coverage"] <= res["coverage"]:
            break
        r2["stubbed"] = ["%08X" % x for x in sorted(STUB_FUNCS)]
        r2["warn"] = r2["warn"] + ["stubbed callee(s) %s" % ", ".join(r2["stubbed"])]
        res = r2
    res.pop("died", None)
    STUB_FUNCS.clear()
    if suite:
        res["suite_edges"] = "%d/%d" % (suite["edges_hit"], suite["edges"])
        if tsw > 1:
            res["sweep_secs"] = round(tsw, 2)
    return res


def check_once(ctx, row, seeds, min_cov, verbose, suite=None):
    t0 = time.time()
    try:
        cand = Candidate(ctx, row)
    except Exception as e:
        return dict(name=row["name"], verdict="ERROR", why=str(e))
    st = dict(nret=0, diff=None, hint=None, better=False, ends={}, traces=[], emu={}, died={})
    INSN_N.clear()
    COVER.pop(row["va"], None)
    BASE.clear(); PLANT.clear(); GUIDE_SEEN.clear(); WHY.clear()
    build_dict(ctx, row)
    cmp_sites(ctx, row)
    ctx.push_cache.clear()          # keyed by address: every candidate sits at SCRATCH_CODE

    def one(s):
        """run both sides on seed s; True when a good-enough hint is in and we can stop"""
        r = Run(ctx, s, row["va"], row["va"], row["va"] + row["size"], scratch=cand, trace=True)
        o = r.go(cand.ret)
        c = Run(ctx, s, SCRATCH_CODE, row["va"], row["va"] + row["size"], cand=cand).go(cand.ret)
        st["traces"].append((s, r.cmps))
        for f, n in r.emu.items():
            st["emu"][f] = st["emu"].get(f, 0) + n
        ek = end_key(o["end"])
        st["ends"][ek] = st["ends"].get(ek, 0) + 1
        if c["end"][0] == "unmapped":
            st["ends"]["cand-unmapped"] = st["ends"].get("cand-unmapped", 0) + 1
        st["nret"] += o["end"][0] in ("ret", "exit")
        if o["end"][0] not in ("ret", "exit") and o.get("callee") is not None:
            st["died"][o["callee"]] = st["died"].get(o["callee"], 0) + 1
        d = first_diff(o, c)
        rich = bool(base_of(s) % 3)                        # globals generated: richer names
        if d and st["diff"] is not None and rich and not st["better"]:
            st["hint"], st["better"], st["diff"] = explain(ctx, s, o, c), True, (s, d)
        if d and st["diff"] is None:
            st["diff"] = (s, d)
            st["hint"], st["better"] = explain(ctx, s, o, c), rich
            if SHOW:
                sy = Sym(ctx, s)
                print("  seed %d calls (orig | cand):" % s)
                for i in range(min(25, max(len(o["events"]), len(c["events"])))):
                    a = sy.call(o["events"][i]) if i < len(o["events"]) else ""
                    b = sy.call(c["events"][i]) if i < len(c["events"]) else ""
                    print("   %s %-60s | %s" % (" " if a == b else "*", a[:60], b[:60]))
        return bool(st["diff"]) and st["better"] and not verbose

    total = 0
    stop = False
    for s in range(seeds):
        total += 1
        if one(s):
            stop = True
            break
    nsuite = 0
    for i, e in enumerate((suite or {}).get("seeds", [])):      # the saved branch-sweep seeds
        if stop:
            break
        if not e["plant"] and e["base"] < seeds:
            continue                                  # a random seed already run above
        g = 2000000 + i
        BASE[g] = e["base"]
        PLANT[g] = {int(a, 16): v for a, v in e["plant"].items()}
        total += 1
        nsuite += 1
        if one(g):
            stop = True
    nguided = 0
    for rnd in range(GUIDE_ROUNDS):
        if stop:
            break
        new = guided_seeds(row, st["traces"], GUIDE_PER_ROUND)
        st["traces"] = []
        if not new:
            break
        for g in new:
            total += 1
            nguided += 1
            if one(g):
                stop = True
                break
    nret, diff, ends = st["nret"], st["diff"], st["ends"]
    hint = st["hint"]
    if nguided:
        ends["guided"] = nguided
    if nsuite:
        ends["suite"] = nsuite
    res = finish(ctx, row, cand, total, min_cov, diff, nret, ends, t0)
    emu = st["emu"]
    res["emu"] = sum(emu.values())                 # orig side, all seeds
    res["emu_own"] = emu.get("own", 0)
    res["emu_top"] = sorted(((n, f) for f, n in emu.items() if f != "own"), reverse=True)[:5]
    res["died"] = st["died"]
    if diff:
        res["hint"] = hint
    return res

# ---------------------------------------------------------------- check-time estimate

# fitted on calibration pass 14 (2441 exact matches, 2026-12-10): secs ~ T_SEED*seeds + T_INSN*emu,
# emu = orig-side emulated instructions over all seeds; measured/predicted 10-90%% = 0.25..1.2
T_SEED, T_INSN = 0.0234, 6.82e-6
EST_SEEDS = 4


def estimate(ctx, row, seeds=32):
    """predict check_all time from the original alone (no candidate needed): EST_SEEDS orig runs."""
    t0 = time.time()
    BASE.clear(); PLANT.clear(); INSN_N.clear()
    build_dict(ctx, row)
    emu, ends = 0, {}
    for sd in range(EST_SEEDS):
        r = Run(ctx, sd, row["va"], row["va"], row["va"] + row["size"])
        o = r.go("eax")
        emu += sum(r.emu.values())
        k = end_key(o["end"])
        ends[k] = ends.get(k, 0) + 1
    COVER.pop(row["va"], None)
    n_seeds = seeds * 1.5                  # typical guided-seed overhead
    e = emu * n_seeds / EST_SEEDS
    t = T_SEED * n_seeds + T_INSN * e
    if 2 * sum(v for k, v in ends.items() if k in ("ret", "exit")) < EST_SEEDS:
        t *= 2                             # most runs die: expect the stubbed-callee rerun as well
    tsw = 0.0
    if load_suite(ctx, row) is None:       # first check sweeps the original (64 random + guided rounds)
        per = T_SEED + T_INSN * emu / EST_SEEDS
        tsw = min(per * 160, per * SWEEP_RAND + SWEEP_SECS)
        t += tsw
    return dict(name=row["name"], va="%08X" % row["va"], size=row["size"], est_secs=round(t, 1),
                lo=round(0.25 * t, 1), hi=round(1.2 * t, 1), emu_est=int(e), ends=ends, sweep_est=round(tsw, 1),
                probe_secs=round(time.time() - t0, 2))


def estimate_main(ctx, funcs, names):
    idx = {}
    tsv = os.path.join(HERE, 'config', "functions.tsv")
    for ln in open(tsv):
        f = ln.rstrip("\n").split("\t")
        if f[0] != "address" and len(f) > 3:
            idx[f[3].lower()] = idx[f[0].lower()] = dict(name=f[3], va=int(f[0], 16), size=int(f[2]), kind="func")
    for n in names:
        row = next((r for r in funcs if r["name"] == n), None) or idx.get(n.lower()) or \
            idx.get(n.lower().replace("0x", "").zfill(8)) or idx.get(n.lower().replace("fun_", "").zfill(8))
        if row is None:
            print("no function", n)
            continue
        e = estimate(ctx, row)
        print("%-40s %s %5d B  check ~%.0fs (%.0f-%.0fs)  probe %.1fs  ends %s%s" % (
            e["name"], e["va"], e["size"], e["est_secs"], e["lo"], e["hi"], e["probe_secs"], e["ends"],
            "  (incl. first-check sweep ~%.0fs)" % e["sweep_est"] if e["sweep_est"] else ""))
    return 0

def sweep_main(ctx, funcs, names, verbose, as_json):
    """sweep the original only (no candidate needed) and save each suite"""
    idx = index_rows()
    for n in names:
        row = next((r for r in funcs if r["name"] == n), None) or lookup(idx, n)
        if row is None:
            print("no function", n)
            continue
        if verbose:
            print("sweep %s %08X" % (row["name"], row["va"]))
        su = sweep(ctx, row, verbose)
        save_suite(row, su)
        if as_json:
            print(json.dumps(su))
            continue
        print(sweep_line(su))
        for e in su["open"][:40 if verbose else 12]:
            print("         open %s %-14s -> %s  %s" % (e["jump"], e["edge"], e["to"], e["why"]))
        if len(su["open"]) > (40 if verbose else 12):
            print("         ... %d open edges in all" % len(su["open"]))
        if verbose:
            for e in su["seeds"]:
                print("         seed %-6d %-5s %s" % (e["base"], e["end"], e["inputs"] or "(random)"))
        sys.stdout.flush()
    return 0


def index_rows():
    idx = {}
    tsv = os.path.join(HERE, 'config', "functions.tsv")
    for ln in open(tsv):
        f = ln.rstrip("\n").split("\t")
        if f[0] != "address" and len(f) > 3:
            idx[f[3].lower()] = idx[f[0].lower()] = dict(name=f[3], va=int(f[0], 16), size=int(f[2]), kind="func")
    return idx


def lookup(idx, n):
    return idx.get(n.lower()) or idx.get(n.lower().replace("0x", "").zfill(8)) or \
        idx.get(n.lower().replace("fun_", "").zfill(8))

# ---------------------------------------------------------------- CLI

def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name)
        v = sys.argv[i + 1] if i + 1 < len(sys.argv) and not sys.argv[i + 1].startswith("--") else ""
        del sys.argv[i:i + (2 if v != "" else 1)]
        return v
    return default


def main():
    os.chdir(HERE)
    seeds = int(opt("--seeds", "64"))
    min_cov = float(opt("--min-cov", "0.9"))
    rows_extra = opt("--rows")
    calib = opt("--calibrate")
    use_try = "--try" in sys.argv
    verbose = "-v" in sys.argv
    global SHOW, AUTO_SWEEP, RESWEEP
    SHOW = "--show" in sys.argv
    AUTO_SWEEP = "--no-sweep" not in sys.argv
    RESWEEP = "--resweep" in sys.argv
    global SWEEP_SECS
    SWEEP_SECS = float(opt("--sweep-secs", SWEEP_SECS))
    as_json = "--json" in sys.argv
    tdir = os.environ.get("U9_TRYDIR", "build/try")          # try.py passes its per-process run folder
    if use_try:
        exe = opt("--exe", os.path.join(tdir, "cand.exe"))
        own = glob.glob(os.path.join(tdir, "*.obj"))
        objs = own + [o for o in glob.glob("build/try/obj/*.obj")
                      if not (os.path.basename(o) == "eval_stubs.obj" and any("eval_stubs_filtered" in x for x in own))]
    else:
        exe = opt("--exe", "build/candidate.exe")
        objs = glob.glob(os.path.join(opt("--objdir", "build/obj"), "*.obj"))
    tried_o = os.path.join(tdir, "tried.obj")
    if use_try and os.path.exists(tried_o):
        objs = [tried_o] + [o for o in objs if o != tried_o]   # tried file wins
    mapf = opt("--map", re.sub(r"\.exe$", ".map", exe))
    manifests = [opt("--manifest", "config/manifest.tsv")] + ([rows_extra] if rows_extra else [])
    names = [a for a in sys.argv[1:] if not a.startswith("-")]
    ctx = Ctx(exe, mapf, objs, manifests)
    funcs = [r for r in ctx.rows if r["kind"] == "func"]
    if "--sweep" in sys.argv:
        return sweep_main(ctx, funcs, [a for a in sys.argv[1:] if not a.startswith("-")], verbose, as_json)
    if "--estimate" in sys.argv:
        return estimate_main(ctx, funcs, [a for a in sys.argv[1:] if not a.startswith("-")])
    if calib is not None:
        res = json.load(open("build/results.json"))
        ok = set(res["pass_list"])
        todo = [r for r in funcs if r["name"] in ok]
        k0 = int(opt("--from", "0"))
        todo = todo[k0:]
        if calib:
            todo = todo[:int(calib)]
    else:
        todo = []
        for n in names:
            hit = [r for r in funcs if r["name"] == n] or \
                  [r for r in funcs if n.lower() in r["name"].lower() or n.lower().lstrip("0x").zfill(8) == "%08x" % r["va"]]
            if not hit:
                print("no func row matches", n)
                return 2
            todo.append(hit[-1])
    tally, stops, callees = {}, {}, {}
    for r in todo:
        res = check_all(ctx, r, seeds, min_cov, verbose)
        for n, f in res.get("emu_top", []):
            c = callees.setdefault(f, [0, 0])
            c[0] += n
            c[1] += 1
        tally[res["verdict"]] = tally.get(res["verdict"], 0) + 1
        if res["verdict"] == "UNTESTED":
            k = ("noret " if res["returns"] == 0 else "low-cov ") + res["stop"]
            stops[k] = stops.get(k, 0) + 1
        if as_json:
            print(json.dumps(res))
        else:
            line = "%-8s %-40s %s %4s B  cov %s  ret %s/%d  %5ss  emu %d own %d  %s" % (
                res["verdict"], res["name"][:40], res.get("va", ""), res.get("size", ""),
                res.get("coverage", "-"), res.get("returns", "-"), res.get("seeds", seeds), res.get("secs", ""),
                res.get("emu", 0), res.get("emu_own", 0), res.get("why", ""))
            print(line)
            for h in res.get("hint", []):
                print("         " + h)
            if verbose and res.get("warn"):
                print("         warn:", "; ".join(res["warn"][:6]))
            if verbose and res.get("ends"):
                print("         ends:", res["ends"])
        sys.stdout.flush()
    if len(todo) > 1:
        print("=== " + "  ".join("%s %d" % kv for kv in sorted(tally.items())))
        if callees and not as_json:
            names = {}
            fi = os.path.join(HERE, 'config', "functions.tsv")
            if os.path.exists(fi):
                for ln in open(fi):
                    c = ln.split("\t")
                    if len(c) > 3 and re.match(r"[0-9A-Fa-f]{8}$", c[0]):
                        names[int(c[0], 16)] = c[3]
            names.update({r["va"]: r["name"] for r in ctx.rows})
            print("=== callees by emulated instructions (orig side, summed over functions):")
            for f, (n, k) in sorted(callees.items(), key=lambda kv: -kv[1][0])[:25]:
                print("  %12d  in %4d fns  %08X %s" % (n, k, f, names.get(f, ctx.fname(f) if hasattr(ctx, "fname") else "")))
        if stops and not as_json:
            print("=== UNTESTED by top stop reason:")
            for k, v in sorted(stops.items(), key=lambda kv: -kv[1])[:40]:
                print("  %5d  %s" % (v, k))
    return 0 if set(tally) <= {"EQUIV"} else 1


if __name__ == "__main__":
    sys.exit(main())
