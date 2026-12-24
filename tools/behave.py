#!/usr/bin/env python3
"""behave.py: behaviour check of ONE object file against u9.exe, without linking, with a per-block report (2026-12-21).

  uv run python behave.py <VA> FILE.cpp [--rows r.tsv] [--sym NAME]     compile only (VC5), then check
  uv run python behave.py <VA> FILE.obj [...]                           an object that exists already
  uv run python behave.py --sweep <VA> ...                              original only: branch reach of both modes
  uv run python behave.py --calibrate N [--from K]                      N matched functions from obj/ (must show no DIFF)
  options: --seeds N (48)  --secs S (20, per mode)  --mode real|stub|both  --json  --md FILE (write the report there)

Built on equiv.py (same emulator, input generator, guided seeds). What is different:
 1. No link step. The function comes from the .obj; its relocations resolve by symbol name: manifest/--rows row, import,
    literal found in u9.exe, or a hex address inside the symbol's own name (f4cab60, g_7abcd8). A callee nobody can place
    stays a wildcard: in stub mode it is paired with whatever the original calls at that point (listed as "assumed").
 2. Two modes. real: callees run (as equiv.py). stub: every game callee and unknown import returns at once with a value the
    seed chooses (so guided seeds can steer branches on callee results); locals whose address was passed are filled with
    chosen data when read. Calls, arguments, stores and the return value are compared. The CRT (>= 7108E0) still runs.
 3. Per block of the original: agrees / differs / after (only ever run after a difference) / not reached.
A test, not a proof: "not reached" is untested, and EQUIV never counts as a byte match.
Known blind spots of stub mode: what a callee does to memory it can reach, except unwritten locals; contents of a local struct
passed by address (reported as a note only); upper bits of a char/short argument of a callee without a typed name."""
import unicorn.x86_const as U_X86
import sys, os, re, json, time, struct, bisect, glob, random, hashlib, subprocess, tempfile
import capstone
import equiv as E
from equiv import *            # layout constants, UC_* names
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UcError
X = capstone.x86
CRT_LO = 0x007108E0
TRAMP = 0x03A00000
RET_SLOT, OUT_SLOT = 0x7D000000, 0x70000000
UNRES = SCRATCH_DATA + 0x200000          # one 32-byte slot per code symbol without an original address
VERSION = 6   # bump when input generation or guidance changes: saved suites are then swept again

# ------------------------------------------------------------------------------------------------ names

def params(dname):
    """argument kinds of a decorated name: list of 1 / 2 / 4 / 8 (bytes that matter), None when not certain"""
    if not dname or not dname.startswith("?") or "@@" not in dname:
        return None
    s = dname.split("@@", 1)[1]
    if not s: return None
    s = s[2:] if s[0] in "YZSTKLCD" else s[3:]
    pos = [0]; types = []
    def name():
        while pos[0] < len(s):
            if s[pos[0]] == "@": pos[0] += 1; return
            if s[pos[0]].isdigit(): pos[0] += 1; continue
            if s[pos[0]] == "?": raise ValueError
            e = s.index("@", pos[0]); pos[0] = e + 1
        raise ValueError
    def ty(ret=False):
        c = s[pos[0]]; pos[0] += 1
        if c == "?" and ret: pos[0] += 1; return ty()
        if c in "CDE": return 1
        if c in "FG": return 2
        if c in "HIJKM": return 4
        if c == "N": return 8
        if c == "X": return 0
        if c == "_":
            c = s[pos[0]]; pos[0] += 1
            return {"N": 1, "J": 8, "K": 8}[c]
        if c == "W": pos[0] += 1; name(); return 4
        if c in "PQRA":
            if s[pos[0]] in "ABCD": pos[0] += 1; ty(); return 4
            raise ValueError                                      # function pointers etc.
        if c in "VUT": name(); return "struct"
        raise ValueError
    try:
        ty(ret=True)
        out = []
        while pos[0] < len(s) and s[pos[0]] not in "@Z":
            if s[pos[0]].isdigit():
                out.append(types[int(s[pos[0]])]); pos[0] += 1; continue
            p0 = pos[0]; t = ty()
            if t == 0: break
            if t == "struct": return None
            if pos[0] - p0 > 1: types.append(t)
            out.append(t)
        return out
    except (ValueError, IndexError, KeyError):
        return None

def own_hex(nm):
    """the address in the symbol's own identifier: the first one (f616120_5ECC60: the tail is the worker's tag for the
    function under test). Special names (??1X, ??_7X) only carry a class name: none."""
    if nm.startswith("??"): return None
    for w in nm.lstrip("?_@").split("@")[0].split("_"):
        m = re.fullmatch(r"(?:0x|00)?([4-9a-bA-B][0-9A-Fa-f]{5})", w) or re.fullmatch(r"[A-Za-z]*?([4-9][0-9A-Fa-f]{5})", w)
        if m and re.search(r"\d", m[1]): return int(m[1], 16)
    return None

# ------------------------------------------------------------------------------------------------ context without a build

class OCtx(E.Ctx):
    def __init__(self, manifests):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".map", delete=False); tmp.close()
        try: super().__init__(E.ORIG, tmp.name, [], [])
        finally: os.unlink(tmp.name)
        self.cand = None
        for m in manifests: self.rows += mcheck.load_manifest(m)
        self.bycand, self.byva = {}, {}
        for r in self.rows:
            p = self.bycand.get(r["cand"])
            if p is None or p["kind"] == "stub" or r["kind"] == "func": self.bycand[r["cand"]] = r
            q = self.byva.get(r["va"])
            if q is None or r["kind"] == "func" or (q["kind"] == "bss" and r["kind"] == "stub"): self.byva[r["va"]] = r
            if r["kind"] == "func" and self.func_at(r["va"]) != r["va"]:
                i = bisect.bisect_left(self.fstarts, r["va"]); self.fstarts.insert(i, r["va"]); self.fends.insert(i, r["va"] + r["size"])
        self.lits, self._pops, self._ecx, self._flt = {}, {}, {}, {}
        self._conv, self.funcrows, self.short = {}, {}, {}
        self.statics = {}                                 # NAME -> [(address, FUNC)]
        for r in self.rows:
            if r["cand"].startswith("static:"):
                q = r["cand"][7:]; n, f = q.rsplit("@?", 1) if "@?" in q else q.split("@", 1)
                self.statics.setdefault(n, []).append((r["va"], "?" + f if "@?" in q else f))
        for r in self.rows:
            if r["kind"] == "func": self.funcrows.setdefault(r["va"], []).append(r)
        self.dblobs = self.rdata_blob + [(s["va"], self.orig.read(s["va"], s["rsize"])) for s in self.orig.secs if s["write"] and s["rsize"]]

    def find(self, nm):
        return self.bycand.get(nm) or (self.bycand.get(nm[1:]) if nm.startswith("_") else None)

    def intext(self, a): return any(lo <= a < hi for lo, hi in self.text)

    def body(self, va, cap=0x1000):
        i = bisect.bisect_right(self.fstarts, va) - 1
        if i < 0 or self.fstarts[i] != va: return []
        return list(self.mdd.disasm(self.orig.read(va, min(self.fends[i] - va + 3, cap)), va))

    def pops(self, va):
        """bytes the callee removes itself, None when unknown"""
        if va not in self._pops:
            r = {(int(x.op_str, 0) if x.op_str else 0) for x in self.body(va, 0x4000) if x.mnemonic == "ret"}
            self._pops[va] = r.pop() if len(r) == 1 else None
        return self._pops[va]

    def reads(self, va):
        """(uses ecx, uses edx) as incoming values: first touch in linear order is a read"""
        if va not in self._ecx:
            st = {"ecx": None, "edx": None}
            # 2026-12-23: the convention of the matched function decides first (4E5C40 is __cdecl: `or ecx, -1` of an inlined
            # strlen was taken for a read of ecx, and every caller with another value left in ecx was a DIFF)
            cv = self.conv(va)
            if cv == "none": self._ecx[va] = (False, False); return self._ecx[va]
            leaf = False
            for x in self.body(va)[:60]:
                if x.mnemonic in ("push",) and x.op_str == "ecx": continue            # VC5: room for one local
                if x.mnemonic in ("xor", "sub") and len(set(x.op_str.split(", "))) == 1:
                    rd, wr = (), (x.op_str.split(",")[0],)
                elif x.mnemonic == "or" and x.op_str.endswith((", 0xffffffff", ", -1")) or x.mnemonic == "and" and x.op_str.endswith(", 0"):
                    rd, wr = (), (x.op_str.split(",")[0],)                               # r = -1 / r = 0, the old value does not matter
                else:
                    try: a, b = x.regs_access()
                    except capstone.CsError: a, b = (), ()
                    rd, wr = [x.reg_name(q) for q in a], [x.reg_name(q) for q in b]
                for r, sub in (("ecx", ("ecx", "cx", "cl", "ch")), ("edx", ("edx", "dx", "dl", "dh"))):
                    if st[r] is None:
                        if any(q in sub for q in rd): st[r] = True
                        elif any(q in sub for q in wr): st[r] = False
                if x.mnemonic in ("call", "ret", "jmp"): leaf = x.mnemonic == "ret"; break
            nm = (self.byva.get(va) or {}).get("cand", "")
            if re.match(r"\?\?[01]|\?.*?@@[A-R][A-D]E", nm) and st["ecx"] is None and not leaf: st["ecx"] = True
            #   leaf: returns without a call and without touching ecx (556480 is one `ret` that a member's name was given to)
            self._ecx[va] = (bool(st["ecx"]), bool(st["edx"]) and cv != "this")
        return self._ecx[va]

    def conv(self, va):
        """from the decorated name of the MATCHED function (func row; stub rows can be declared wrongly): none = no register
        argument (__cdecl, __stdcall), this = only ecx, fast, None = no such name"""
        if va not in self._conv:
            nm = next((r["cand"] for r in self.funcrows.get(va, ()) if r["cand"].startswith("?")), "")
            t = nm.split("@@", 1)[1] if "@@" in nm and not nm.startswith("??_") and "$" not in nm else ""
            c = t[1:2] if t[:1] in tuple("YSTKLCD") else t[2:3]           # Y free, S/K/C static member: convention next; else const letter first
            self._conv[va] = {"A": "none", "G": "none", "I": "fast", "E": "this"}.get(c)
        return self._conv[va]

    def canon(self, v):
        """string literals can exist twice in u9.exe: point every copy at the first one"""
        if not (self.img_lo <= v < self.bss_lo) or self.intext(v): return v
        if v not in self.lits:
            self.lits[v] = v
            try: raw = self.orig.read(v, 256)
            except Exception: raw = b""
            k = raw.find(b"\0") if raw else -1
            if 0 < k < 3 and raw[:k + 1] in self.short: self.lits[v] = self.short[raw[:k + 1]]
            #   "%d" and "%s" exist up to 11 times; short strings only when the file under test has that literal (583E30, 2026-12-23)
            elif k == 0 and v in self.short: self.lits[v] = self.short[b"\0"]
            if k >= 3 and all(32 <= c < 127 or c in (9, 10, 13) for c in raw[:k]):
                h = self.literal(raw[:k + 1]); self.lits[v] = h if h is not None else v
        return self.lits[v]

    def literal(self, key):
        for base, blob in self.dblobs:
            k = blob.find(key)
            while k >= 0:
                if k == 0 or len(key) <= 8 and key[-1:] != b"\0" or blob[k - 1] == 0: return base + k
                k = blob.find(key, k + 1)
        return None

class OCand:
    """a function of an .obj placed at SCRATCH_CODE, every relocation resolved by name"""
    def __init__(self, ctx, row, obj, sym=None):
        self.ctx, self.row = ctx, row
        self.warn, self.assumed, self.unknown_data = [], [], []
        c = self.coff = E.COFF(obj); d = c.defined()
        self.dname = sym or self.pick(ctx, row, c, d)
        s = d[self.dname]; self.secno = s["sec"]; self.val = s["val"]; sec = c.secs[s["sec"] - 1]
        later = sorted(q["val"] for q in c.syms.values() if q["sec"] == s["sec"] and q["cls"] in (2, 3)
                       and q["val"] > s["val"] and not q["name"].startswith((".", "$")))
        self.length = (later[0] if later else sec["size"]) - s["val"]
        self.data, self.pcode, self.priv, self.unres = bytearray(), [], {}, {}
        self.uname = {}; self.refs, self.guess, self.loose = [], {}, False
        code = bytearray(sec["raw"][s["val"]:s["val"] + self.length])
        self.fix(code, sec, s["val"], SCRATCH_CODE)
        if self.unknown_data and not self.guess:
            self.guess = self.pair(row)
            if self.guess:                                   # place them and relocate again
                self.data, self.pcode, self.priv, self.unres, self.uname = bytearray(), [], {}, {}, {}
                self.warn, self.unknown_data, self.refs = [], [], []
                self.assumed = ["%s = %06X (%s)" % (n[:60], a, "a guess: several fit" if self.loose else "the only fitting address left in the original") for n, a in self.guess.items()]
                code = bytearray(sec["raw"][s["val"]:s["val"] + self.length]); self.fix(code, sec, s["val"], SCRATCH_CODE)
        self.code = bytes(code); self.ret = E.ret_kind(self.dname)

    def pair(self, row):
        """globals without an address: the data addresses the original uses and this file does not, in order of use"""
        O = []
        for i in self.ctx.mdd.disasm(self.ctx.orig.read(row["va"], row["size"]), row["va"]):
            for op in i.operands:
                v = op.imm & 0xFFFFFFFF if op.type == X.X86_OP_IMM else op.mem.disp & 0xFFFFFFFF if op.type == X.X86_OP_MEM else 0
                if self.ctx.img_lo + 0x1000 <= v < self.ctx.img_hi and (v >= self.ctx.data_lo or v in self.ctx.orig.iat) and v not in O: O.append(v)
        left = [v for v in O if v not in {t for n, t, _ in self.refs if n is None}]; out = {}; U = {}
        for n, _, add in self.refs:
            if n: U.setdefault(n, []).append(add)
        for n, adds in U.items():
            fit = [v - adds[0] for v in left if all(v - adds[0] + x in O for x in adds)]
            if not fit or len(set(adds)) == 1 and len(U) > len(left): return {}
            if len(fit) > 1: self.loose = True
            out[n] = fit[0]; left = [v for v in left if v - fit[0] not in adds]
        return out

    @staticmethod
    def pick(ctx, row, c, d):
        fn = [n for n, s in d.items() if c.secs[s["sec"] - 1]["ch"] & 0x20 and not n.startswith((".", "$", "__ehhandler", "__unwind", "__catch"))]
        r = [x["cand"] for x in ctx.rows if x["kind"] == "func" and x["va"] == row["va"]]
        for n in fn:
            if n in r or n.lstrip("_") in r or "_" + n in r: return n
        h = [n for n in fn if own_hex(n) == row["va"]]
        if len(h) == 1: return h[0]
        free = [n for n in fn if not (ctx.find(n) and ctx.find(n)["va"] != row["va"]) and own_hex(n) is None]
        if len(free) == 1: return free[0]
        raise RuntimeError("which function is it? use --sym or --rows; the file defines " + ", ".join(fn[:12]))

    def fix(self, buf, sec, lo, base):
        for off, symi, typ in sec["rel"]:
            if not lo <= off < lo + len(buf) - 3: continue
            p = off - lo; add, = struct.unpack_from("<i", buf, p); s = self.coff.syms.get(symi)
            if s is None or typ not in (6, 7, 0x14): self.warn.append("relocation type %#x ignored" % typ); continue
            t = self.addr(s, add, typ == 0x14)
            if typ != 0x14: self.refs.append((s["name"] if s["name"] in self.unknown_data else None, t, add))
            struct.pack_into("<I", buf, p, (t - (base + p + 4) if typ == 0x14 else t) & 0xFFFFFFFF)

    def code_sym(self, nm):
        if nm not in self.unres:
            a = UNRES + 32 * len(self.unres); self.unres[nm] = a; self.uname[a] = nm; self.pcode.append((a, a + 32))
        return self.unres[nm]

    def addr(self, s, add, call):
        ctx, nm = self.ctx, s["name"]
        if s["sec"] == -1: return s["val"] + add
        if s["sec"] == self.secno and self.val <= s["val"] + (add if nm.startswith(".") else 0) < self.val + max(self.length, 1) \
                and not (s["cls"] == 2 and nm != self.dname):
            return SCRATCH_CODE + s["val"] - self.val + add
        if nm in self.guess: return self.guess[nm] + add
        r = ctx.find(nm)
        if nm.startswith("??_C@") and s["sec"] > 0:       # a literal is what it says, not what its row says (426A60: "%d" with the row of "%i")
            raw = self.coff.secs[s["sec"] - 1]["raw"][s["val"]:]; key = raw[:raw.find(b"\0") + 1]; h = r["va"] if r else None
            if r and self.at(h, len(key)) not in (key, None): self.warn.append("the row of %s points to %r" % (nm[:40], self.at(h, len(key)))); h = None
            if h is None: h = ctx.literal(key)
            if h is not None:
                if len(key) < 4 and key not in ctx.short:
                    ctx.short[key] = h; ctx.lits.clear()
                    if key == b"\0": ctx.short.update({q["va"]: h for q in ctx.rows if q["cand"].startswith("??_C@_00A@")})
                return h + add
            return self.private(s, nm) + add
        if r: return r["va"] + add
        m = re.match(r"__imp__(.+?)(?:@\d+)?$", nm)
        if m:
            if m[1] in ctx.orig_iat_by_name: return ctx.orig_iat_by_name[m[1]] + add
            self.warn.append("import %s is not in u9.exe" % m[1]); return self.code_sym(nm)
        if nm in ("___except_list", "__except_list"): return add
        code = call or s["sec"] > 0 and self.coff.secs[s["sec"] - 1]["ch"] & 0x20 or s["sec"] == 0 and s["typ"] == 0x20
        h = own_hex(nm) if not nm.startswith(("$", "??_", "__real")) else None
        if h is not None:
            if code and ctx.func_at(h) == h or not code and ctx.img_lo <= h < ctx.img_hi and not ctx.intext(h):
                self.assumed.append("%s = %06X (from its name)" % (nm[:60], h))
                if code and nm.startswith("?"): TYNAME.setdefault(h, nm)
                return h + add
        if code and not call and nm.startswith("$L") and self.ehh() and s["sec"] != self.secno:
            return self.ehh() + add                       # the /GX handler: its address stays on the stack and is read as garbage (5CC030)
        if code: return self.code_sym(nm) + (add if s["cls"] != 3 else 0)
        return self.private(s, nm) + add

    def ehh(self):
        """the exception handler the original pushes in its prologue, None without one"""
        if not hasattr(self, "_ehh"):
            I = list(self.ctx.md.disasm(self.ctx.orig.read(self.row["va"], min(self.row["size"], 48)), self.row["va"]))[:12]; self._ehh = None
            if any("fs:[0]" in i.op_str for i in I):
                p = [int(i.op_str, 16) for i in I if i.mnemonic == "push" and i.op_str.startswith("0x")]
                self._ehh = next((v for v in p if self.ctx.intext(v)), None)
        return self._ehh

    def at(self, va, n):
        try: return self.ctx.orig.read(va, n)
        except Exception: return None

    def private(self, s, nm):
        k = (s["sec"], s["val"], nm if s["sec"] == 0 else "")
        if k in self.priv: return self.priv[k]
        m = re.fullmatch(r"(.+)\$S\d+", nm)              # a static: rows `static:NAME@FUNC`, FUNC a function of this object (447240: it read a private 0)
        if m:
            fs = self.coff.defined()
            for v, f in self.ctx.statics.get(m[1], ()):
                if f in fs: self.priv[k] = v; return v
            if s["sec"] > 0 and self.coff.secs[s["sec"] - 1]["ch"] & 0x80 and nm not in self.unknown_data: self.unknown_data.append(nm)   # no row: say so
        if s["sec"] == 0:                                  # a global nobody has placed
            self.unknown_data.append(nm); raw, sec = b"\0" * max(s["val"], 256), None
        else:
            sec = self.coff.secs[s["sec"] - 1]
            nxt = sorted(q["val"] for q in self.coff.syms.values() if q["sec"] == s["sec"] and q["val"] > s["val"])
            raw = sec["raw"][s["val"]:(nxt[0] if nxt and not nm.startswith(".") else sec["size"])]
            key = None
            if nm.startswith("??_C@") or nm.startswith("$SG"): key = raw[:raw.index(b"\0") + 1] if b"\0" in raw else None
            elif nm.startswith("__real@"): key = raw[:8] if nm.startswith("__real@8") else raw[:4]
            h = self.ctx.literal(key) if key else None
            if h is not None and nm.startswith('$SG') and 1 < len(key) < 4: self.ctx.short.setdefault(key, h); self.ctx.lits.clear()
            if h is not None: self.priv[k] = h; return h
            if key is None and nm.startswith("??_7"): self.assumed.append(nm + " (vtable without a row: any address accepted)")
        while len(self.data) % 16: self.data.append(0)
        o = len(self.data); self.priv[k] = SCRATCH_DATA + o; self.data += raw
        if sec and sec["rel"]:
            b = bytearray(raw); self.fix(b, sec, s["val"], self.priv[k]); self.data[o:o + len(b)] = b
        return self.priv[k]

# ------------------------------------------------------------------------------------------------ guidance for float compares

FP_INS, FP_JCC, FCMP = {}, {}, {}          # x87 instructions; compare -> its jump's (end, taken target); seed -> compares seen

def fp_sites(ctx, row):
    FP_INS.clear(); FP_JCC.clear(); FCMP.clear()
    ins = list(ctx.mdd.disasm(ctx.orig.read(row["va"], row["size"]), row["va"]))
    for k, i in enumerate(ins):
        if i.mnemonic[0] != "f": continue
        FP_INS[i.address] = i
        if i.mnemonic.startswith(("fcom", "fucom")):
            for j in ins[k + 1:k + 10]:
                if j.mnemonic[0] == "j":
                    if j.mnemonic != "jmp" and j.op_str.startswith("0x"): FP_JCC[i.address] = (j.address + j.size, int(j.op_str, 16))
                    break
                if j.mnemonic in ("call", "ret"): break

_cmp_sites, _guided = E.cmp_sites, E.guided_seeds

E.NOFLAGS = E.NOFLAGS | {"pop", "fld", "fst", "fstp", "fild", "fistp", "fadd", "fsub", "fmul", "fdiv", "fsubr", "fdivr", "fxch", "fchs", "faddp",
                          "fsubp", "fmulp", "fsubrp", "fldcw", "fld1", "fldz"}     # x87 work leaves the integer flags alone
DEFS = {}                                 # compare -> [the load each register operand comes from, or None]

def cmp_sites(ctx, row):
    _cmp_sites(ctx, row); fp_sites(ctx, row); DEFS.clear()
    ins = list(ctx.mdd.disasm(ctx.orig.read(row["va"], row["size"]), row["va"])); at = {i.address: k for k, i in enumerate(ins)}
    lab = {int(i.op_str, 16) for i in ins if i.mnemonic[0] == "j" and i.op_str.startswith("0x")}
    for k, i in enumerate(ins):                              # cmp r, N ... ja; jmp [r*4+table] with other work in between
        if i.mnemonic == "jmp" and "*4" in i.op_str and k and ins[k - 1].mnemonic in ("ja", "jae"):
            q = k - 2
            while q > 0 and ins[q].mnemonic in E.NOFLAGS and q > k - 9: q -= 1
            if ins[q].mnemonic == "cmp" and ins[q].op_str.split(",")[1].strip()[:1].isdigit():
                E.SWITCH_N.setdefault(ins[q].address, min(int(ins[q].op_str.split(",")[1], 0) - (ins[k - 1].mnemonic == "jae"), 63))
    fam = {r: (E.SUBREG[r][0]) for r in E.SUBREG}
    for a in E.CMP_SITES:
        k = at.get(a)
        if k is None: continue
        out = []
        for op in ins[k].operands:
            d = None
            if op.type == X.X86_OP_REG and ins[k].reg_name(op.reg) in fam:
                f = fam[ins[k].reg_name(op.reg)]; q = k
                while q > 0 and q > k - 16 and ins[q].address not in lab:
                    q -= 1; w = ins[q]
                    if w.mnemonic[0] == "j" or w.mnemonic in ("call", "ret"): break
                    if any(fam.get(w.reg_name(z)) == f for z in w.regs_access()[1]):
                        if w.mnemonic in ("mov", "movsx", "movzx") and w.operands[1].type == X.X86_OP_MEM and not w.operands[1].mem.segment: d = (w.address, w.operands[1].size)
                        break
            out.append(d)
        DEFS[a] = out

def guided_seeds(row, traces, cap, done=None, edges=None):
    """float compares first (half of the room), then equiv.py's integer guidance"""
    out = []; blocks = E.COVER.get(row["va"], set())
    for s, _ in traces:
        if len(out) >= max(1, cap // 2): break
        for addr, x, px, y, py in FCMP.get(s, []):
            j = FP_JCC.get(addr)
            if not j or x is None or y is None: continue
            if done is not None and edges is not None:
                if not any(e in edges and e not in done for e in ((j[0], j[0]), (j[0], j[1]))): continue
            elif j[0] in blocks and j[1] in blocks: continue
            for p, other in ((px, y), (py, x)):
                if not p or other != other or abs(other) > 1e30: continue
                sl, enc, inv = p; d = max(1.0, abs(other) * .01)
                for tag, t in (("eq", other), ("lo", other - d), ("hi", other + d)):
                    key = ("fp", addr, sl, tag, E.base_of(s) % 4)
                    if key in E.GUIDE_SEEN: continue
                    E.GUIDE_SEEN.add(key)
                    try: b = enc(inv(t))
                    except (OverflowError, ValueError, ZeroDivisionError, struct.error): continue
                    out.append(E.child_seed(s, addr, sl, b, len(b)))
                    if len(out) >= max(1, cap // 2): break
    return out + _guided(row, traces, max(0, cap - len(out)), done, edges) if cap > len(out) else out

def late(s, addr, sl):
    """the same slot, changed by the last stubbed call before the compare (key: call number << 32 | address)"""
    n = CMPN.get(s, {}).get(addr, 0)
    if n and sl < (1 << 32) and not OUT_SLOT <= sl < REG_SLOT + 0x1000 and not ARG_SLOT <= sl < ARG_SLOT + 0x1000: return n << 32 | sl

def late_seeds(row, traces, cap, done, edges):
    """a field checked again after a call: only a callee that changes it opens the branch"""
    out = []; blocks = E.COVER.get(row["va"], set())
    def opened(j): return any(e in edges and e not in done for e in ((j[0], j[0]), (j[0], j[1]))) if done is not None and edges is not None else not (j[0] in blocks and j[1] in blocks)
    def add(s, addr, sl, tag, b):
        key = ("late", addr, sl & 0xFFFFFFFF if sl < 0x01400000 else 0, tag, E.base_of(s) % 3)
        if key in E.GUIDE_SEEN: return
        E.GUIDE_SEEN.add(key); out.append(E.child_seed(s, addr, sl, b, len(b)))
    for s, cmps in traces:
        if len(out) >= cap: break
        for addr, mn, ops, *_ in cmps:
            j = E.CMP_SITES[addr][1:3]
            if len(ops) != 2 or mn == "cmps" or not opened(j): continue
            for (va, sa, sz), (vb, sb, _) in (ops, ops[::-1]):
                sl = late(s, addr, sa) if sa is not None else None
                if sl is None: continue
                m = (1 << (8 * sz)) - 1
                for tag, v in enumerate((0, 1, vb & m) if mn in ("test", "and") else (vb, (vb + 1) & m, (vb - 1) & m)):
                    if v != va: add(s, addr, sl, tag, (v & m).to_bytes(sz, "little"))
        for addr, x, px, y, py in FCMP.get(s, []):
            j = FP_JCC.get(addr)
            if not j or x is None or y is None or not opened(j): continue
            for p, o in ((px, y), (py, x)):
                sl = late(s, addr, p[0]) if p else None
                if sl is None or o != o or abs(o) > 1e30: continue
                for tag, t in (("eq", o), ("lo", o - max(1.0, abs(o) * .01)), ("hi", o + max(1.0, abs(o) * .01))):
                    try: add(s, addr, sl, tag, p[1](p[2](t)))
                    except (OverflowError, ValueError, ZeroDivisionError, struct.error): pass
    return out[:cap]

def all_guided(row, traces, cap, done=None, edges=None):
    a = late_seeds(row, traces, max(1, cap // 3), done, edges) if BRun.stub else []
    return a + guided_seeds(row, traces, cap - len(a), done, edges)

LIMIT = [0]                               # wall-clock end of a sweep (0 = none); one run never takes more than RUN_SECS
RUN_SECS = 1.5
CMPN = {}                                 # seed -> {compare: stubbed calls made before it}
E.cmp_sites, E.guided_seeds = cmp_sites, all_guided
_lvalue = E.Sym.lvalue
E.Sym.lvalue = lambda self, a, depth=0: "%s (changed by call #%d)" % (_lvalue(self, a & 0xFFFFFFFF, depth), a >> 32) if a >> 32 else \
    "result of call #%d" % ((a - RET_SLOT) // 8) if RET_SLOT <= a < RET_SLOT + 0x8000 else \
    "output +%X of argument %d of call #%d" % (a & 0x3FF, (a >> 10) & 7, (a - OUT_SLOT) >> 13) if OUT_SLOT <= a < OUT_SLOT + 0x1000000 else _lvalue(self, a, depth)

# ------------------------------------------------------------------------------------------------ one traced run

class BRun(E.Run):
    stub = False
    oracle = None                         # the original's calls on the same seed (candidate runs only)
    def __init__(self, ctx, seed, entry, own_lo, own_hi, cand=None, budget=300_000, scratch=None, trace=False):
        super().__init__(ctx, seed, entry, own_lo, own_hi, cand=cand, budget=budget, scratch=scratch, trace=trace)
        self.cand, self.t0 = cand, time.time()
        self.segs, self.evs, self.oblk = [{}], [], entry      # stores between two calls; the calls; own block now
        self.path = []                                        # own blocks in order, with the segment they ran in
        self.esc, self.wr, self.fill, self.alias, self.w4 = [], set(), {}, {}, set()
        self.late = {}
        for a, v in E.PLANT.get(seed, {}).items():
            if a >> 32: self.late.setdefault(a >> 32, []).append((a & 0xFFFFFFFF, v))
        self.uc.mem_map(TRAMP, PAGE, E.UC_PROT_ALL)
        self.pcread = {}; self.fst, self.fmem, self.fcmp = [], {}, []           # x87 provenance (trace runs of the original only)
        if trace and FP_INS: self.uc.hook_add(E.UC_HOOK_CODE, self.on_fp, begin=own_lo, end=own_hi - 1)
        if self.stub:
            self.uc.hook_add(UC_HOOK_MEM_WRITE, self.on_stkw, begin=STACK_LO, end=ESP0 - 1)
            self.uc.hook_add(UC_HOOK_MEM_READ, self.on_stkr, begin=STACK_LO, end=ESP0 - 1)

    def on_read(self, uc, access, addr, size, value, _):
        super().on_read(uc, access, addr, size, value, _)
        self.pcread[uc.reg_read(UC_X86_REG_EIP)] = addr

    def on_cmp(self, uc, addr, size, _):
        CMPN.setdefault(self.seed, {})[addr] = self.nphantom
        n = len(self.cmps); super().on_cmp(uc, addr, size, _)
        if len(self.cmps) == n + 1 and any(DEFS.get(addr, ())) and E.CMP_SITES[addr][3] is None:
            a, mn, ops, *rest = self.cmps[-1]; ops = list(ops)
            for k, d in enumerate(DEFS[addr]):
                if d and k < len(ops) and d[0] in self.pcread:       # the slot the register was really loaded from
                    ops[k] = (ops[k][0], self.slotify(self.pcread[d[0]]), min(ops[k][2], d[1]))
            self.cmps[-1] = (a, mn, ops, *rest)

    def on_fp(self, uc, addr, size, _):
        """follow float slots through the FPU: each stack entry is (slot, size, inverse) with inverse(target) = the value the
        slot needs for the entry to become target. At a compare, both sides are known: plant what flips it."""
        i = FP_INS.get(addr)
        if i is None: return
        if addr in FP_JCC: CMPN.setdefault(self.seed, {})[addr] = self.nphantom
        m = i.mnemonic; st = self.fst; op = i.operands[0] if i.operands else None; mem = op is not None and op.type == X.X86_OP_MEM
        def ea():
            q = op.mem; g = lambda r: uc.reg_read(E.SUBREG[i.reg_name(r)][0]) if r else 0
            return (g(q.base) + g(q.index) * q.scale + q.disp) & 0xFFFFFFFF
        def mv(kind="f"):
            """(value, provenance) of the memory operand"""
            a = ea(); n = op.size
            try: b = bytes(uc.mem_read(a, n))
            except UcError: return None, None
            if kind == "i": v = float(int.from_bytes(b, "little", signed=True)); enc = lambda x, n=n: int(round(x)).to_bytes(n, "little", signed=True)
            elif n in (4, 8): v = struct.unpack("<f" if n == 4 else "<d", b)[0]; enc = lambda x, n=n: struct.pack("<f" if n == 4 else "<d", x)
            else: return None, None
            if a in self.fmem: return v, self.fmem[a]
            if n == 4 and kind == "f" and (a in self.writes or STACK_LO <= a < ESP0) and a not in self.alias:
                a = self.lastread.get((int.from_bytes(b, "little"), 4), a)      # copied here by an integer mov
            sl = self.slotify(a); return v, (sl, enc, lambda t: t) if sl is not None else None
        def top(k=0):
            t = (uc.reg_read(UC_X86_REG_FPSW) >> 11) & 7; q = uc.reg_read(UC_X86_REG_FP0 + ((t + k) & 7))
            man, ex = q
            try: return (-1.0 if ex & 0x8000 else 1.0) * man * 2.0 ** ((ex & 0x7FFF) - 16383 - 63)
            except OverflowError: return float("inf")
        def pop():
            if st: st.pop()
        def ref(k): return st[-1 - k] if len(st) > k else None
        def idx(o): return int(re.search(r"\((\d)\)", i.reg_name(o.reg))[1]) if "(" in i.reg_name(o.reg) else 0
        try:
            if m in ("fld", "fild"):
                st.append((mv("i" if m == "fild" else "f")[1]) if mem else ref(idx(op)))
            elif m in ("fld1", "fldz", "fldpi", "fldl2e", "fldln2"): st.append(None)
            elif m in ("fst", "fstp"):
                if mem:
                    a = ea()
                    if STACK_LO <= a < STACK_HI or LAZY_PTR_LO <= a:
                        self.fmem.pop(a, None)
                        if ref(0): self.fmem[a] = ref(0)
                elif idx(op) and len(st) > idx(op): st[-1 - idx(op)] = ref(0)
                if m == "fstp": pop()
            elif m in ("fist", "fistp"):
                if m == "fistp": pop()
            elif m == "fxch":
                k = idx(i.operands[-1]) or (1 if not i.operands else 0) or 1
                if len(st) > k: st[-1], st[-1 - k] = st[-1 - k], st[-1]
            elif m == "fchs":
                if ref(0): sl, en, f = st[-1]; st[-1] = (sl, en, lambda t, f=f: f(-t))
            elif m == "fabs": pass
            elif m in ("fcom", "fcomp", "fcompp", "fucom", "fucomp", "fucompp"):
                x, px = top(), ref(0)
                if mem: y, py = mv()
                else: k = idx(op) if op is not None and i.operands else 1; k = k or 1; y, py = top(k), ref(k)
                if m.endswith("pp"): pop(); pop()
                elif m.endswith("p"): pop()
                self.fcmp.append((addr, x, px, y, py))
            elif m[:4] in ("fadd", "fsub", "fmul", "fdiv"):
                base = m[1:4]; pp = m.endswith("p") and m not in ("fsubrp", "fdivrp") or m in ("fsubrp", "fdivrp"); rev = "r" in m[4:]
                if mem: x, px = top(), ref(0); y, py = mv(); dst = 0
                else:
                    o = [idx(q) for q in i.operands]; k = max(o) if o else 1
                    dst = k if pp or (len(o) > 1 and o[0] == k) else 0; oth = 0 if dst else k
                    x, px, y, py = top(dst), ref(dst), top(oth), ref(oth)
                if rev: x, px, y, py = y, py, x, px               # result = x op y
                new = None
                if px and y is not None:
                    sl, en, f = px
                    g = {"add": lambda t: t - y, "sub": lambda t: t + y, "mul": (lambda t: t / y) if y else None, "div": lambda t: t * y}[base]
                    if g: new = (sl, en, lambda t, f=f, g=g: f(g(t)))
                elif py and x is not None:
                    sl, en, f = py
                    g = {"add": lambda t: t - x, "sub": lambda t: x - t, "mul": (lambda t: t / x) if x else None, "div": (lambda t: x / t) if x else None}[base]
                    if g: new = (sl, en, lambda t, f=f, g=g: f(g(t)))
                if len(st) > dst: st[-1 - dst] = new
                if pp: pop()
            elif m[0] == "f" and m not in ("fnstsw", "fstsw", "fnstcw", "fldcw", "fwait", "fnclex", "ftst", "fxam"): del st[:]
        except (IndexError, TypeError, KeyError, ZeroDivisionError): del st[:]

    def callee_pops(self, tgt):
        return self.ctx.pops(tgt)                             # from the exe: a stubbed callee's page is never mapped

    def slotify(self, a):
        return self.alias[a] if a in self.alias else super().slotify(a)

    def on_stkw(self, uc, access, addr, size, value, _):
        for i in range(addr, addr + size):
            self.wr.add(i); self.fill.pop(i, None); self.alias.pop(i, None); self.w4.discard(i)
        if size == 4 and self.code_lo <= uc.reg_read(UC_X86_REG_EIP) < self.code_hi: self.w4.add(addr)

    def on_stkr(self, uc, access, addr, size, value, _):
        """a local nobody has written, reached through an address given to a stubbed callee: the callee's output"""
        if not self.esc or addr + size > ESP0 or all(i in self.wr or i in self.fill for i in range(addr, addr + size)): return
        best = None
        for p, n, k in self.esc:
            if p <= addr < p + 0x400 and (best is None or p >= best[0]): best = (p, n, k)
        if best is None: return
        p, n, k = best
        for a in range(p + ((addr - p) & ~3), addr + size, 4):
            sl = OUT_SLOT + (n & 0x7FF) * 0x2000 + (k & 7) * 0x400 + (a - p)
            v = struct.pack("<I", E.gen_dword(self.seed, sl))
            for i in range(4):
                if a + i not in self.wr and a + i not in self.fill:
                    uc.mem_write(a + i, v[i:i + 1]); self.fill[a + i] = p; self.alias[a + i] = sl + i
        if size in (1, 2, 4): self.lastread[(int.from_bytes(uc.mem_read(addr, size), "little"), size)] = addr

    def on_write(self, uc, access, addr, size, value, _):
        super().on_write(uc, access, addr, size, value, _)
        g = self.segs[-1]; v = value & ((1 << (8 * size)) - 1)
        if size == 4 and (v >> 16 == (SCRATCH_CODE if self.cand else self.own_lo) >> 16 or self.code_lo <= v < self.code_hi):
            # a return address, or a byte/short over a stale one (see ev_diff): only a low half that cannot be an address is compared
            for i in range(4): g[addr + i] = ("private" if i > 1 or self.code_lo <= v < self.code_hi else (v >> (8 * i)) & 0xFF, self.oblk)
            return
        if size == 4 and isinstance(self.writes.get(addr), int):
            w = self.ctx.canon(v)
            if w != v:
                for i in range(4): g[addr + i] = ((w >> (8 * i)) & 0xFF, self.oblk)
                return
            if SCRATCH_DATA <= v < SCRATCH_DATA + 0x400000:
                for i in range(4): g[addr + i] = ("private", self.oblk)
                return
        for i in range(addr, addr + size):
            if i in self.writes: g[i] = (self.writes[i], self.oblk)

    def norm(self, v):
        if STACK_LO <= v < STACK_HI: return "stk"
        if SCRATCH_CODE < v < SCRATCH_CODE + 0x400000 or self.own_lo < v < self.own_hi: return "ret"   # an address inside the function
        #   itself = a return address left on the stack (uninitialised by-value argument, 4D7850, 646E60): moves with the code layout
        if SCRATCH_CODE <= v < SCRATCH_CODE + 0x400000: return v - SCRATCH_CODE + self.own_lo
        if SCRATCH_DATA <= v < SCRATCH_DATA + 0x400000: return "private"
        return self.ctx.canon(v)

    def on_block(self, uc, addr, size, ud):
        self.nb = getattr(self, "nb", 0) + 1
        if not self.nb & 63 or self.nb == 1:
            now = time.time()
            if now - self.t0 > RUN_SECS or LIMIT[0] and now > LIMIT[0]: self.end = ("timeout",); self.halt(); return
        pb = self._cur_blk
        own = self.code_lo <= addr < self.code_hi
        if own:
            self.oblk = addr; self.path.append((addr, len(self.evs)))
            if len(self.path) > 60000: self.end = ("timeout",); self.halt(); return
        elif pb and self.code_lo <= pb[0] < self.code_hi and addr != SENTINEL and not TRAMP <= addr < TRAMP + PAGE:
            if self.leave(uc, addr, size, pb): return
        elif TRAMP <= addr < TRAMP + PAGE:
            self._prev_blk, self._cur_blk = self._cur_blk, (addr, size); return
        super().on_block(uc, addr, size, ud)

    def com_call(self, pb, ret, obj):
        """COM (stdcall, object pushed as argument 1): the call goes through the vtable of argument 1, so ecx is only a scratch
        register (N1l 594140, 593B80: false 'this' differences on DirectDraw calls)"""
        try:
            i = None
            for x in self.ctx.mdd.disasm(bytes(self.uc.mem_read(pb[0], pb[1])), pb[0]): i = x
            if i is None or i.address + i.size != ret or i.mnemonic != "call" or i.operands[0].type != 3 or not i.operands[0].mem.base: return False
            r = getattr(U_X86, "UC_X86_REG_" + i.reg_name(i.operands[0].mem.base).upper())
            return self.uc.reg_read(r) == struct.unpack("<I", self.uc.mem_read(obj, 4))[0]
        except (UcError, AttributeError): return False

    def leave(self, uc, addr, size, pb):
        """own code calls or jumps out: record it; in stub mode answer it here (True = handled)"""
        # a made-up function pointer that happens to be the address of the function under test in the OTHER run: one side would
        # call out, the other call itself (5CF850): nothing can be learned after this point
        if (self.own_lo <= addr < self.own_hi) if self.cand else (SCRATCH_CODE <= addr < SCRATCH_CODE + 0x400000):
            self.end = ("timeout",); self.halt(); return True
        ctx = self.ctx; esp = uc.reg_read(UC_X86_REG_ESP)
        ret, = struct.unpack("<I", uc.mem_read(esp, 4))
        iscall = ret == pb[0] + pb[1]
        imp = ctx.import_slots.get(addr)
        tgt = ("?", self.cand.uname.get(addr)) if self.cand and addr in self.cand.uname else imp or addr
        rt = tgt                                             # the callee whose convention and type apply here, same on both sides
        if isinstance(tgt, tuple):
            q = self.oracle[len(self.evs)]["tgt"] if self.oracle and len(self.evs) < len(self.oracle) else None
            rt = BIND.get(tgt[1]) or (q if isinstance(q, int) else tgt)
        known = isinstance(rt, int) and ctx.func_at(rt) == rt
        if not iscall and not (known or isinstance(tgt, tuple)): return False       # a jump into nowhere: equiv.py's rules
        crt = isinstance(tgt, int) and known and tgt >= CRT_LO
        if crt and tgt not in E.CRT_STUBS: return False                             # effects are compared, not the call
        P = ctx.pops(rt) if known else None
        cdecl = False
        if iscall:
            post = bytes(uc.mem_read(ret, 3))
            if P is None and post[0] in (0x81, 0x83) and post[1] == 0xC4: P = 0; cdecl = True
            nb = P if P else min(self.count_pushes(pb[0], ret), 64)
            if P is None: P = nb
        else: nb = P or 0; P = P or 0
        nb = min(nb, 64)
        try: args = struct.unpack("<%dI" % (nb // 4), uc.mem_read(esp + 4, nb)) if nb else ()
        except UcError: args = ()
        ecx, edx = uc.reg_read(UC_X86_REG_ECX), uc.reg_read(UC_X86_REG_EDX)
        ue, ud = ctx.reads(rt) if known else (False, False) if imp else (iscall, False)
        if ue and not known and args and ecx != args[0] and self.com_call(pb, ret, args[0]): ue = False
        slot = self.call_slot(ret, esp) if iscall else None
        self.evs.append(dict(tgt=tgt, ecx=self.norm(ecx) if ue else None, edx=self.norm(edx) if ud else None, raw=(ecx, edx),
                             args=tuple(self.norm(a) for a in args), blk=self.oblk, slot=slot, virt=slot is not None and not imp,
                             locs=self.locals(uc, args)))
        self.segs.append({})
        if len(self.evs) > 1500: self.end = ("timeout",); self.halt(); return True
        if not self.stub or crt: return False
        if imp and (imp.split("!", 1)[1] in E.IMPORT_STUBS or imp.split("!", 1)[1] in ("ExitProcess", "exit", "_exit", "abort")): return False
        # stubbed: choose the result
        n = self.nphantom = self.nphantom + 1
        for k, a in enumerate(((ecx,) if ue else (0,)) + args[:6]):
            if esp < a < ESP0:
                self.esc = [q for q in self.esc if q[0] != a] + [(a, n, k)]
                for i in [i for i, p in self.fill.items() if p == a]: self.fill.pop(i); self.alias.pop(i, None)
                if a in self.w4 and h32(E.base_of(self.seed), "out", n, k) & 1:    # an initialised local: half of the seeds change it
                    osl = OUT_SLOT + (n & 0x7FF) * 0x2000 + (k & 7) * 0x400
                    uc.mem_write(a, struct.pack("<I", E.gen_dword(self.seed, osl)))
                    for i in range(4): self.alias[a + i] = osl + i
                    self.fmem.pop(a, None)
        for a, v in self.late.get(n, ()):
            try: uc.mem_write(a, bytes([v]))
            except UcError:
                self.on_unmapped(uc, E.UC_MEM_WRITE_UNMAPPED, a, 1, 0, None); uc.mem_write(a, bytes([v]))
        nm = tyname(ctx, rt) if known else tgt[1] or "" if isinstance(tgt, tuple) else ""
        sl = RET_SLOT + 8 * n; eax = E.gen_dword(self.seed, sl)
        if nm.startswith("??0"): eax = ecx                                          # constructors return this
        elif args and re.match(r"\?[^?].*?@@(?:Y.|[A-R][A-D].|[STKLCD].)(?:\?[A-D])?[VUT]", nm): eax = args[0]
        else:
            for sz, m in ((4, 0xFFFFFFFF), (2, 0xFFFF), (1, 0xFF)): self.lastread[(eax & m, sz)] = sl
        uc.reg_write(UC_X86_REG_EAX, eax); uc.reg_write(UC_X86_REG_EDX, E.gen_dword(self.seed, sl + 4))
        uc.reg_write(UC_X86_REG_ECX, h32(E.base_of(self.seed), "ecx", n))
        self._prev_blk, self._cur_blk = self._cur_blk, (addr, size)
        uc.mem_write(esp + P, struct.pack("<I", ret)); uc.reg_write(UC_X86_REG_ESP, esp + P + 4)
        if self.is_float(uc, rt, nm, ret, iscall):
            k = E.gen_dword(self.seed, sl); f = struct.unpack("<f", struct.pack("<I", k))[0]
            if not 1e-6 < abs(f) < 1e9: f = (k % 4001 - 2000) / 8.0
            uc.mem_write(TRAMP + 0x800, struct.pack("<d", f))
            uc.mem_write(TRAMP, b"\xdd\x05" + struct.pack("<I", TRAMP + 0x800) + b"\xc3")
            uc.reg_write(UC_X86_REG_ESP, esp + P); uc.reg_write(UC_X86_REG_EIP, TRAMP)
            self.fst.append((sl, lambda x: struct.pack("<f", x), lambda t: t))
        else: uc.reg_write(UC_X86_REG_EIP, ret)
        return True

    def locals(self, uc, args):
        out = []
        if self.stub:
            for k, a in enumerate(args[:6]):
                if STACK_LO <= a < ESP0:
                    n = 0
                    while n < 64 and a + n in self.wr: n += 1
                    out.append((k, bytes(uc.mem_read(a, n))))
        return out

    def is_float(self, uc, tgt, nm, ret, iscall):
        """does the callee return in st0? its typed name, else how the call site uses the FPU next"""
        kd = E.ret_kind(nm)
        if kd != "unknown": return kd == "st0"
        key = tgt if isinstance(tgt, int) else None
        if key in self.ctx._flt and key is not None: return self.ctx._flt[key]
        v = False
        if iscall:
            for x in self.ctx.md.disasm(bytes(uc.mem_read(ret, 64)), ret):
                m = x.mnemonic
                if m[0] == "f" and m not in ("fnstcw", "fldcw", "fnclex", "fninit", "fwait"):
                    v = not m.startswith(("fld", "fild", "fbld")); break
                if m[0] == "j" or m in ("call", "ret"): break
        if key is not None and self.ctx.func_at(key) == key: self.ctx._flt[key] = v
        return v

    def go(self, ret):
        o = super().go(ret)
        if self.fcmp: FCMP[self.seed] = self.fcmp[:300]
        o.update(segs=self.segs, evs=self.evs, path=self.path, locs=None)
        if isinstance(o.get("eax"), int): o["eax"] = self.norm(o["eax"])
        return o

# ------------------------------------------------------------------------------------------------ comparison

BIND, TYNAME = {}, {}                     # candidate symbol without an address -> original callee; callee -> typed name from the candidate

def tyname(ctx, va):
    n = (ctx.byva.get(va) or {}).get("cand", "")
    return n if n.startswith("?") else TYNAME.get(va, n)

def same(a, b): return a == b or a == "private" or b == "private"

def ev_diff(ctx, a, b, bind):
    """None or text: what differs between two calls"""
    ta, tb = a["tgt"], b["tgt"]
    if isinstance(tb, tuple):
        if bind.setdefault(tb[1], ta) != ta: return "calls something else"
    elif ta != tb: return "calls something else"
    known = isinstance(ta, int) and ctx.func_at(ta) == ta
    nm = tyname(ctx, ta) if known else ""
    ps = params(nm)
    typed = ps is not None and sum(2 if p == 8 else 1 for p in ps) == len(a["args"])
    if typed: w = [q for p in ps for q in ((4, 4) if p == 8 else (p,))]
    n = min(len(a["args"]), len(b["args"]))
    if known and ctx.pops(ta) and len(a["args"]) != len(b["args"]): return "number of arguments"
    for i in range(n):
        x, y = a["args"][i], b["args"][i]
        if same(x, y): continue
        o = x if y == "ret" else y if x == "ret" else None                # a short/byte written over a stale return address: the low half is
        if o is None and isinstance(x, int) and isinstance(y, int) and x >> 16 == y >> 16 == a["blk"] >> 16 and not x & 0xFFFF: o = x   # low half 0: ours is then the entry itself
        if isinstance(o, int) and o >> 16 == a["blk"] >> 16:              # data, the upper half moves with the code (6313E0: 0063FFFF)
            a.setdefault("soft", []).append("argument %d: its upper half is an old return address" % (i + 1)); continue
        if isinstance(x, int) and isinstance(y, int):
            if typed and w[i] < 4 and not (x ^ y) & ((1 << (8 * w[i])) - 1): continue
            if not typed and not (x ^ y) & 0xFF: a.setdefault("soft", []).append("argument %d: only the upper bits differ" % (i + 1)); continue
        return "argument %d" % (i + 1)
    # __fastcall with a char/short first (ecx) or second (edx) argument: only its low bits are the argument (4F0530 -> 5B6A60(short, ...))
    fw = (ps + [4, 4])[:2] if ps and "@@YI" in nm and 8 not in ps and "struct" not in ps else [4, 4]
    low = lambda i: fw[i] < 4 and "raw" in a and "raw" in b and not (a["raw"][i] ^ b["raw"][i]) & ((1 << (8 * fw[i])) - 1)
    if a["ecx"] is not None and b["ecx"] is not None and not same(a["ecx"], b["ecx"]) and not low(0): return "this (ecx)"
    if a["edx"] is not None and b["edx"] is not None and not same(a["edx"], b["edx"]) and not low(1): return "edx argument"
    for (k, p), (k2, q) in zip(a["locs"], b["locs"]):
        m = min(len(p), len(q))
        if k == k2 and p[:m] != q[:m]: a.setdefault("soft", []).append("local passed as argument %d has other contents" % (k + 1)); break
    return None

def merged(segs):
    m = {}
    for g in segs:
        for k, v in g.items(): m[k] = v[0]
    return m

def compare(ctx, o, c, bind):
    """(kind, segment, orig block, text) of the first difference; kind None = clean, 'cut' = clean as far as both ran"""
    eo, ec = o["end"][0], c["end"][0]
    cut = eo in E.LIMIT_ENDS or ec in E.LIMIT_ENDS or "error" in (eo, ec) or "import" in (eo, ec)
    A, B = o["evs"], c["evs"]
    for i in range(min(len(A), len(B))):                     # stores before call i, then call i
        d = seg_diff(o["segs"], c["segs"], i, False)
        t = ev_diff(ctx, A[i], B[i], bind)
        if t: return ("call", i, A[i]["blk"], "call #%d: %s" % (i + 1, t), i)
        if d and not cut_moved(o, c, d): return ("store", i, d[1], None, d[0])
    n = min(len(A), len(B))
    if cut: return ("cut", n, None, None, None)
    if len(A) != len(B):
        blk = A[n]["blk"] if len(A) > n else o["path"][-1][0] if o["path"] else None
        return ("call", n, blk, "call #%d: %s" % (n + 1, "candidate stops calling" if len(A) > n else "candidate makes an extra call"), n)
    if o["end"] != c["end"]: return ("end", n, o["path"][-1][0], "end: orig %s | cand %s" % (E.fmt_end(o["end"]), E.fmt_end(c["end"])), None)
    d = seg_diff(o["segs"], c["segs"], n, True)
    if d and not cut_moved(o, c, d): return ("store", n, d[1], None, d[0])
    for k in ("eax", "al", "ax", "edx:eax", "st0", "fptop", "esp", "ebx", "esi", "edi", "ebp"):
        if not same(o.get(k), c.get(k)):
            return ("return" if k in ("eax", "al", "ax", "edx:eax", "st0") else "stack/registers", n, o["path"][-1][0],
                    "%s: orig %s | cand %s" % (k, E.hx(o.get(k)), E.hx(c.get(k))), None)
    return (None, n, None, None, None)

def seg_diff(so, sc, i, last):
    a, b = so[i], sc[i]
    if a.keys() == b.keys() and all(a[k][0] == b[k][0] for k in a): return None
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k), b.get(k)
        if x and y and same(x[0], y[0]): continue
        if x and not y or y and not x:                       # the same store on the other side of a neighbouring call?
            v, other = (x, sc) if x else (y, so)
            if any(0 <= j < len(other) and k in other[j] and same(other[j][k][0], v[0]) for j in (i - 1, i + 1)): continue
        return (k, x[1] if x else None)
    return None

def cut_moved(o, c, d):
    """a store that differs inside one segment only because it moved: final memory agrees and both runs ended"""
    if o["end"] != c["end"] or o["end"][0] not in ("ret", "exit") or len(o["evs"]) != len(c["evs"]): return False
    ma, mb = merged(o["segs"]), merged(c["segs"])
    return d[1] is None and same(ma.get(d[0]), mb.get(d[0]))

# ------------------------------------------------------------------------------------------------ the check

def blocks_of(ctx, row):
    """static blocks of the original: [(lo, hi, last mnemonic)], split after calls too (as the emulator does)"""
    ins = list(ctx.mdd.disasm(ctx.orig.read(row["va"], row["size"]), row["va"]))
    edges = E.branch_edges(ctx, row)
    lead = {row["va"]} | {t for _, t in edges}
    tab = [int(m[1], 16) for i in ins if i.mnemonic == "jmp" for m in [re.search(r"\*4 \+ (0x[0-9a-f]+)\]", i.op_str)] if m]
    stop = min([t for t in tab if row["va"] <= t < row["va"] + row["size"]] or [row["va"] + row["size"]])
    ins = [i for i in ins if i.address < stop]
    for i, n in zip(ins, ins[1:]):
        if i.mnemonic[0] == "j" or i.mnemonic in ("call", "ret"): lead.add(n.address)
        if i.mnemonic == "jmp" and i.op_str.startswith("0x"): lead.add(int(i.op_str, 16))
    out, cur = [], None
    for i in ins:
        if i.address in lead or cur is None:
            cur = [i.address, 0, "", 0]; out.append(cur)
        cur[1] = i.address + i.size; cur[2] = i.mnemonic; cur[3] += 1
    return [b for b in out if not (b[2] in ("nop", "int3") and b[3] <= 15 and b[0] not in {t for _, t in edges})]

def suite_file(row, mode): return os.path.join(E.suite_dir(), mode + "_v2", "%08X.json" % row["va"])

def get_suite(ctx, row, mode, secs):
    BRun.stub = mode == "stub"; E.Run = BRun; ctx.push_cache.clear()
    key = hashlib.blake2b(ctx.orig.read(row["va"], row["size"]) + BASEKEY(ctx, row) + b"%d" % VERSION, digest_size=8).hexdigest()
    p = suite_file(row, mode)
    try:
        su = json.load(open(p))
        if su["key"] == key: return su
    except (OSError, ValueError, KeyError): pass
    E.SWEEP_SECS = secs; LIMIT[0] = time.time() + 1.5 * secs
    su = E.sweep(ctx, row); LIMIT[0] = 0; su["key"] = key; su["mode"] = mode
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".%d" % os.getpid(), "w") as f: json.dump(su, f)
    os.replace(p + ".%d" % os.getpid(), p)
    return su
REALRUN = E.Run

def BASEKEY(ctx, row):
    k, E.Run = E.Run, REALRUN
    try: return E.suite_key(ctx, row).encode()
    finally: E.Run = k

def run_mode(ctx, row, cand, mode, seeds, secs):
    su = get_suite(ctx, row, mode, secs)
    E.INSN_N.clear(); E.COVER.pop(row["va"], None); E.BASE.clear(); E.PLANT.clear(); E.GUIDE_SEEN.clear(); E.WHY.clear()
    E.build_dict(ctx, row); E.cmp_sites(ctx, row); ctx.push_cache.clear()
    todo = list(range(seeds))
    for i, e in enumerate(su["seeds"]):
        if not e["plant"] and e["base"] < seeds: continue
        g = 2000000 + i; E.BASE[g] = e["base"]; E.PLANT[g] = {int(a, 16): v for a, v in e["plant"].items()}
        E.WHY[g] = []; todo.append(g)
    todo = todo[seeds:] + todo[:seeds]                        # the covering seeds first: a time cap costs random ones
    lo, hi = row["va"], row["va"] + row["size"]
    R = dict(mode=mode, clean=set(), after=set(), bad={}, edges=set(), nclean=0, ndiff=0, ncut=0, soft={}, n=0, suite=su)
    BIND.clear(); bind = {}; t0 = time.time(); traces = []
    def both(s):
        r = BRun(ctx, s, lo, lo, hi, scratch=cand, trace=True); o = r.go(cand.ret)
        BRun.oracle = o["evs"]
        try: c = BRun(ctx, s, SCRATCH_CODE, lo, hi, cand=cand).go(cand.ret)
        finally: BRun.oracle = None
        return r, o, c
    if cand.unres:                                            # who is who, before anything is judged: majority over the seeds
        votes = {}
        for s in todo[:16]:
            if time.time() - t0 > secs / 3: break
            _, o, c = both(s)
            for a, b in zip(o["evs"], c["evs"]):
                if isinstance(b["tgt"], tuple):
                    if isinstance(a["tgt"], int) and ctx.func_at(a["tgt"]) == a["tgt"]: votes.setdefault(b["tgt"][1], {}).setdefault(a["tgt"], []).append(s)
                elif a["tgt"] != b["tgt"]: break
        for n, v in votes.items(): BIND[n] = max(v, key=lambda q: len(v[q]))
        for n, va in BIND.items(): TYNAME.setdefault(va, n)
        ctx._flt.clear(); ctx.push_cache.clear(); bind = dict(BIND); t0 = time.time()
    def one(s):
        r, o, c = both(s)
        traces.append((s, r.cmps)); R["n"] += 1; R["edges"] |= {e for e in r.edges}
        b0 = dict(bind); kd, seg, blk, txt, what = compare(ctx, o, c, bind)
        for e in o["evs"]:
            for q in e.get("soft", []): R["soft"].setdefault((e["blk"], q), s)
        if kd is None: R["nclean"] += 1; R["clean"] |= {b for b, _ in o["path"]}; return
        if kd == "cut": R["ncut"] += 1; R["clean"] |= {b for b, g in o["path"] if g < seg}; return
        R["ndiff"] += 1; bind.clear(); bind.update(b0)
        if blk is None:                                       # only the candidate stores there: the segment's last branch
            bs = [b for b, g in o["path"] if g == seg]; blk = bs[-1] if bs else lo
        first = next((k for k, (b, g) in enumerate(o["path"]) if g == seg and b == blk), None)
        for k, (b, g) in enumerate(o["path"]):
            if g < seg: R["clean"].add(b)
            elif b != blk: (R["after"] if first is None or k > first else R["clean"] if kd != "store" else R["after"]).add(b)
        q = R["bad"].setdefault(blk, dict(n=0, kind=kd, text=None))
        q["n"] += 1
        if q["text"] is None or (E.base_of(s) % 3 and not q.get("rich")):
            sy = E.Sym(ctx, s); L = [txt] if txt else []
            if kd == "call":
                f = lambda e: sy.call((e["tgt"] if not isinstance(e["tgt"], tuple) else e["tgt"][1], e["ecx"] if e["ecx"] is not None else "-", e["args"], e["slot"])) if e else "(no call)"
                L += ["orig " + f(o["evs"][what] if what < len(o["evs"]) else None), "cand " + f(c["evs"][what] if what < len(c["evs"]) else None)]
            elif kd == "store":
                a = what & ~3
                def dw(sg):
                    bs = [sg[seg].get(a + i) for i in range(4)]
                    if all(x is None for x in bs): return "(not written)"
                    if any(x and isinstance(x[0], str) for x in bs): return "a pointer to the stack or private data"
                    return sy.value(sum(((x[0] if x else 0) << (8 * i)) for i, x in enumerate(bs)))
                L += ["store %s: orig %s | cand %s" % (sy.lvalue(a), dw(o["segs"]), dw(c["segs"]))]
            q.update(text=L, seed=s, rich=bool(E.base_of(s) % 3), kind=kd, inputs=(su["seeds"][s - 2000000]["inputs"] if 2000000 <= s < 3000000 else E.describe(ctx, s))[:300])
    for s in todo:
        if time.time() - t0 > secs: R["capped"] = True; break
        one(s)
    R["bind"] = bind; R["secs"] = round(time.time() - t0, 1)
    E.COVER.pop(row["va"], None)
    return R

def check(ctx, row, cand, seeds=48, secs=20.0, modes=("real", "stub")):
    t0 = time.time(); ctx._flt.clear(); RS = [run_mode(ctx, row, cand, m, seeds, secs) for m in modes]
    B = blocks_of(ctx, row); starts = [b[0] for b in B]; lo_edges = E.branch_edges(ctx, row)
    def fold(s):
        out = set()
        for a in s:
            i = bisect.bisect_right(starts, a) - 1
            if i >= 0 and a < B[i][1]: out.add(i)
        return out
    clean = set().union(*(fold(R["clean"]) for R in RS)); after = set().union(*(fold(R["after"]) for R in RS))
    bad = {}
    for R in RS:
        for a, q in R["bad"].items():
            for i in fold([a]): bad.setdefault(i, []).append(dict(q, mode=R["mode"]))
    st = ["differs" if i in bad else "agrees" if i in clean else "after" if i in after else "not reached" for i in range(len(B))]
    tot = sum(b[3] for b in B) or 1; share = lambda k: sum(b[3] for b, s in zip(B, st) if s == k) / tot
    eh = {e for R in RS for e in R["edges"] if e in lo_edges}
    nd = sum(R["ndiff"] for R in RS); reach = 1 - share("not reached"); er = len(eh) / len(lo_edges) if lo_edges else 1.0
    v = "DIFF" if nd else "EQUIV" if reach >= .9 and er >= .9 and any(R["nclean"] for R in RS) else "UNTESTED"
    if v == "DIFF" and (cand.unknown_data or cand.loose): v = "DIFF?"
    return dict(va="%08X" % row["va"], size=row["size"], sym=cand.dname, verdict=v, reach=round(reach, 3), edges=len(lo_edges), edges_hit=len(eh),
                agrees=round(share("agrees"), 3), differs=round(share("differs"), 3), after=round(share("after"), 3),
                secs=round(time.time() - t0, 1), modes={R["mode"]: dict(n=R["n"], clean=R["nclean"], diff=R["ndiff"], cut=R["ncut"], secs=R["secs"], capped=bool(R.get("capped"))) for R in RS},
                blocks=[(b[0], b[1], s) for b, s in zip(B, st)], bad={B[i][0]: q for i, q in bad.items()},
                open=[(e, lab) for e, lab in sorted(lo_edges.items(), key=lambda q: q[1][0]) if e not in eh],
                soft=sorted({(b, q) for R in RS for b, q in R["soft"]}), assumed=cand.assumed + ["%s = %s (paired by call order)" % (k[:60], "%06X" % x if isinstance(x, int) else x) for R in RS for k, x in R["bind"].items()],
                unknown=cand.unknown_data, warn=cand.warn)

def report(ctx, row, r, full=False):
    f = ctx.global_names(); gn = {a: n for a, _, n in f}
    L = ["# Behaviour of %06X (%d B): %s" % (row["va"], row["size"], r["verdict"]),
         "Reached %.0f%% of the instructions, %d of %d branch directions. Agrees %.0f%%, differs %.0f%%, only after a difference %.0f%%, not reached %.0f%%." % (
             100 * r["reach"], r["edges_hit"], r["edges"], 100 * r["agrees"], 100 * r["differs"], 100 * r["after"], 100 * (1 - r["reach"])),
         "Runs: " + "; ".join("%s %d (%d clean, %d differ, %d cut short)%s" % (m, q["n"], q["clean"], q["diff"], q["cut"], " time cap" if q["capped"] else "") for m, q in r["modes"].items()), ""]
    if r["verdict"].startswith("DIFF"):
        L.append("## Differs: start here")
        for a, qs in sorted(r["bad"].items()):
            for q in qs:
                L.append("- block %06X (%s callees, %d runs), %s" % (a, q["mode"], q["n"], q["kind"])); L += ["    " + t for t in q["text"] or []]
                if q.get("inputs"): L.append("    with " + q["inputs"])
        L.append("")
    if r["open"]:
        reached = {e[0] for e in (x for x in E.branch_edges(ctx, row))} - {e[0] for e, _ in r["open"]}
        L.append("## Not reached: untested, compare these with the disassembly by hand")
        for a, b in ranges(r["blocks"], "not reached"):
            calls = [gn.get(int(i.op_str, 16), i.op_str) for i in ctx.md.disasm(ctx.orig.read(a, b - a), a) if i.mnemonic == "call" and i.op_str.startswith("0x")]
            L.append("- %06X-%06X (%d B)%s" % (a, b, b - a, ", calls " + ", ".join(calls[:5]) if calls else ""))
        g = [(ja, lab) for (e, (ja, lab)) in r["open"] if any(x <= ja < y and s != "not reached" for x, y, s in r["blocks"])]
        if g: L.append("  closed branches at reached jumps: " + ", ".join("%06X %s" % q for q in g[:30]))
        L.append("")
    for k, t in (("after", "## Only run after a difference: check again once that is fixed"), ("agrees", "## Agrees: leave the logic alone, only instruction form is open")):
        q = ranges(r["blocks"], k)
        if q: L += [t, "  " + ", ".join("%06X-%06X" % x for x in q), ""]
    if r["soft"]: L += ["## Notes (not counted as differences)"] + ["- block %06X: %s" % q for q in r["soft"][:15]] + [""]
    if r["unknown"]: L += ["Globals without a row (their addresses are unknown, so a difference may be false; add rows): " + ", ".join(r["unknown"][:15]), ""]
    if r["assumed"]: L += ["Assumed: " + "; ".join(sorted(set(r["assumed"]))[:20]), ""]
    if r["warn"]: L += ["Warnings: " + "; ".join(sorted(set(r["warn"]))[:8]), ""]
    return "\n".join(L)

def ranges(bl, k):
    out = []
    for a, b, s in bl:
        if s != k: continue
        if out and out[-1][1] == a: out[-1] = (out[-1][0], b)
        else: out.append((a, b))
    return out

# ------------------------------------------------------------------------------------------------ CLI

def compile_cpp(src, obj):
    """VC5 compile only; include/ of the folder the file belongs to (match/ or a run folder), else match/include"""
    import vc5
    src = os.path.abspath(src); d = os.path.dirname(src); inc = next((q for q in (os.path.join(d, "include"), os.path.join(d, "..", "include")) if os.path.isdir(q)), os.path.join(HERE, "include"))
    z = lambda p: "Z:" + os.path.abspath(p).replace("/", "\\")
    p = vc5.run(["wine", vc5.CL, "/c", "/nologo"] + vc5.flags_for(src) + ["/I" + z(inc), z(src), "/Fo" + z(obj)])
    return None if p.returncode == 0 and os.path.exists(obj) else (p.stdout + p.stderr)

def rowof(va):
    q = E.lookup(E.index_rows(), "%08x" % va)
    if not q: raise SystemExit("no function %06X in config/functions.tsv" % va)
    return dict(kind="func", name=q["name"], va=va, size=q["size"], cand="")

def mutate(ctx, r, obj, n, q, k, seeds, secs, modes, t):
    """plant k small bugs (inverted branch, constant off by one) in blocks reported as agreeing: does the check see them?"""
    rnd = random.Random(r["va"]); base = OCand(ctx, r, obj, n); rel = set()
    for off, _, _ in base.coff.secs[base.secno - 1]["rel"]: rel |= set(range(off - base.val, off - base.val + 4))
    good = [(a - r["va"], b - r["va"]) for a, b, s in q["blocks"] if s == "agrees"]; sites = []
    for i in ctx.mdd.disasm(base.code[:r["size"]], 0):
        if not any(a <= i.address < b for a, b in good): continue
        if i.address < 4 and i.mnemonic == "push" and i.op_str in ("-1", "0xffffffff"): continue   # /GX prologue: the EH state, no behaviour on a normal path (12 of 13 "misses" in the 2026-12-22 run)
        if i.mnemonic[0] == "j" and i.mnemonic not in ("jmp", "jecxz"): sites.append(("branch", i.address + (1 if i.bytes[0] == 0x0F else 0), i))
        elif i.imm_offset and i.imm_offset + i.address not in rel and i.mnemonic in ("mov", "push", "cmp", "test", "add", "and", "or") and "esp" not in i.op_str: sites.append(("constant", i.address + i.imm_offset, i))
        # review 2026-12-22: the commonest real mistake is a neighbouring field (offset +-4), which the two kinds above never plant
        if i.disp_offset and i.disp_offset + i.address not in rel and i.mnemonic in ("mov", "cmp", "lea", "add", "sub", "test", "fld", "fstp", "fmul", "fadd") and "esp" not in i.op_str and "ebp" not in i.op_str and i.disp >= 8: sites.append(("field", i.address + i.disp_offset, i))
    only = os.environ.get("BEHAVE_MUTANTS")          # e.g. BEHAVE_MUTANTS=field
    if only: sites = [q for q in sites if q[0] in only.split(",")]
    for kd, at, i in rnd.sample(sites, min(k, len(sites))):
        c = OCand(ctx, r, obj, n); b = bytearray(c.code); b[at] ^= (4 if kd == "field" else 1); c.code = bytes(b)
        t.setdefault(("seen " if 0 else "") + kd + " planted", []).append(0)
        v = check(ctx, r, c, seeds, secs, modes); hit = v["verdict"].startswith("DIFF")
        t.setdefault("bug seen" if hit else "bug missed", []).append(0)
        if not hit: t.setdefault(kd + " missed", []).append(0)
        near = hit and any(a <= i.address + r["va"] + 0x40 and a + 0x40 >= i.address + r["va"] for a in v["bad"])
        print("   mutant %s %s at %06X: %s%s" % (kd, i.mnemonic + " " + i.op_str, r["va"] + i.address, "seen" if hit else "MISSED", (" near" if near else " elsewhere: " + ",".join("%06X" % a for a in list(v["bad"])[:4])) if hit else ""), flush=True)

def main():
    a = sys.argv[1:]
    def opt(n, d=None):
        if n in a: i = a.index(n); v = a[i + 1]; del a[i:i + 2]; return v
        return d
    seeds, secs = int(opt("--seeds", 48)), float(opt("--secs", 20)); mode = opt("--mode", "both"); rows = opt("--rows"); sym = opt("--sym"); md = opt("--md")
    modes = ("real", "stub") if mode == "both" else (mode,); js = "--json" in a; k0 = int(opt("--from", 0)); cal = opt("--calibrate"); mins = int(opt("--min-size", 60)); nmut = int(opt("--mutate", 0))
    near = []
    if len(a) > 1 and a[1].endswith(".cpp") and "/scratch/" in os.path.abspath(a[1]):      # a worker's file: the row files next to it
        near = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(a[1])), "*.tsv"))); own = a[1][:-4] + ".tsv"
        near = [q for q in near if not os.path.samefile(q, own)] + [own] if os.path.exists(own) else near
    man = [os.path.join(HERE, 'config', 'manifest.tsv')] + near + ([rows] if rows else [])
    ctx = OCtx(man)
    if "--sweep" in a:
        for v in [x for x in a if not x.startswith("--")]:
            row = rowof(int(v, 16)); E_ = E.branch_edges(ctx, row); hit = set(); out = []
            for m in modes:
                su = get_suite(ctx, row, m, secs); op = {(x["jump"], x["edge"], x["to"]) for x in su["open"]}
                h = {("%08X" % ja, lab, "%08X" % e[1]) for e, (ja, lab) in E_.items()} - op; hit |= h; out.append("%s %d/%d cov %.2f %ss%s" % (m, su["edges_hit"], su["edges"], su["coverage"], su["secs"], " capped" if su["capped"] else ""))
            print("%06X %5d B  %s  together %d/%d" % (row["va"], row["size"], "  ".join(out), len(hit), len(E_)), flush=True)
        return 0
    if cal:
        ok = set(json.load(open(os.path.join(HERE, 'build', 'results.json')))["pass_list"]); fr = [r for r in ctx.rows if r["kind"] == "func" and r["name"] in ok and r["size"] >= mins and r["va"] < CRT_LO]
        random.Random(7).shuffle(fr); idx = {}
        for o in glob.glob(os.path.join(HERE, 'build', 'obj', "*.obj")):
            try: d = E.COFF(o).defined()
            except Exception: continue
            for n in d: idx.setdefault(n, o)
        t = {}
        for r in fr[k0:k0 + int(cal)]:
            n = next((q for q in (r["cand"], "_" + r["cand"]) if q in idx), None)
            if not n: continue
            try: q = check(ctx, r, OCand(ctx, r, idx[n], n), seeds, secs, modes)
            except Exception as e: q = dict(verdict="ERROR", why=repr(e)[:200])
            t.setdefault(q["verdict"], []).append(q.get("reach", 0))
            if nmut and q["verdict"] in ("EQUIV", "UNTESTED"): mutate(ctx, r, idx[n], n, q, nmut, seeds, secs, modes, t)
            print("%-8s %06X %5d B reach %s edges %s/%s %ss %s" % (q["verdict"], r["va"], r["size"], q.get("reach"), q.get("edges_hit"), q.get("edges"), q.get("secs"), q.get("why") or "; ".join(str(x["mode"]) + ": " + " / ".join(x["text"] or [x["kind"]]) for z in q.get("bad", {}).values() for x in z)[:260]), flush=True)
        print("===", {k: len(v) for k, v in t.items()}); return 0
    va, f = int(a[0], 16), a[1]; row = rowof(va); tmp = None
    if f.endswith(".cpp"):
        tmp = os.path.join(tempfile.mkdtemp(prefix="behave_"), "c.obj"); err = compile_cpp(f, tmp)
        if err: print("COMPILE FAIL " + "\n".join(l for l in err.splitlines() if "error" in l)[:1500]); return 1
    try: r = check(ctx, row, OCand(ctx, row, tmp or f, sym), seeds, secs, modes)
    except RuntimeError as e: print(json.dumps(dict(verdict="ERROR", why=str(e))) if js else "ERROR " + str(e)); return 1
    finally:
        if tmp:
            if os.path.exists(tmp): os.unlink(tmp)
            os.rmdir(os.path.dirname(tmp))
    if js: print(json.dumps({k: v for k, v in r.items() if k not in ("blocks", "bad", "open")}))
    else: print(report(ctx, row, r))
    if md: open(md, "w").write(report(ctx, row, r))
    return 0 if r["verdict"] == "EQUIV" else 1

if __name__ == "__main__": sys.exit(main())
