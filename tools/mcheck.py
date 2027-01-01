#!/usr/bin/env python3
"""Generalized per-function byte-match checker (Phase 1+).

MATCH = every compiler-controlled byte identical. Linker-filled operands
(absolute data addresses, address immediates, relative call/jmp targets) are
masked only when they resolve, in BOTH images, to the same manifest symbol at
the same offset. Data objects are additionally verified byte-for-byte whole.

Manifest TSV columns: kind  orig_name  orig_va(hex)  size(decimal)  cand_sym
  kind=func : byte-compare the function; cand_sym is a substring of the .map name
  kind=data : verify `size` bytes equal; provides alias for address masking
  kind=bss  : alias only (no file content)
  kind=stub : alias only (external function, e.g. CRT rand); no byte compare
"""
import re, struct, subprocess, sys, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ver

ORIG = ver.ORIG


_IAT = {}


def iat_map(exe):
    """{IAT slot VA: 'dll!function' (or 'dll!#ordinal')} read from the PE import directory."""
    key = os.path.abspath(exe)
    if key in _IAT:
        return _IAT[key]
    d = open(exe, "rb").read()
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    nsec, optsz = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
    opt = pe + 24
    base = struct.unpack_from("<I", d, opt + 28)[0]
    imp_rva = struct.unpack_from("<I", d, opt + 96 + 8)[0]
    secs = []
    for i in range(nsec):
        o = opt + optsz + 40 * i
        vsz, rva, rsz, roff = struct.unpack_from("<IIII", d, o + 8)
        secs.append((rva, max(vsz, rsz), roff))

    def off(rva):
        for sr, sz, ro in secs:
            if sr <= rva < sr + sz:
                return ro + rva - sr
        raise ValueError(f"rva {rva:#x} outside sections")

    def cstr(rva):
        o = off(rva)
        return d[o:d.index(b"\0", o)].decode("latin-1")
    out = {}
    o = off(imp_rva)
    while True:
        oft, _, _, name, ft = struct.unpack_from("<IIIII", d, o)
        if not (oft or name or ft):
            break
        dll = cstr(name).lower()
        lookup = oft or ft
        i = 0
        while True:
            t = struct.unpack_from("<I", d, off(lookup) + 4 * i)[0]
            if not t:
                break
            fn = f"#{t & 0xFFFF}" if t & 0x80000000 else cstr(t + 2)
            out[base + ft + 4 * i] = f"{dll}!{fn}"
            i += 1
        o += 20
    _IAT[key] = out
    return out


def iat_range():
    """where the original keeps its import addresses: 0x740000-0x741000 in 1.19f, elsewhere in other versions"""
    lo = min(iat_map(ORIG)) & ~0xFFF
    return lo, lo + 0x1000


_REV = {}


def cand_import(exe, a):
    """'dll!function' for an IAT slot of the candidate: from its import directory when it has one,
    else None (the candidate reaches imports through manifest-aliased globals, masked as symbols)."""
    try:
        return iat_map(exe).get(a)
    except ValueError:
        if exe not in _REV:
            _REV[exe] = {v: n for n, v in parse_map(exe).items()}
        n = _REV[exe].get(a)
        return f"(cand symbol {n})" if n else None


TAIL_STATS = []
_NEXT = {}
_TAIL_OK = {}
TAIL = 1024  # how far behind a function its own switch tables may start; contents are compared entry by entry, beyond it a reference fails. 576 until 2026-12-23: 5F5CB0 (90,956 B) has jump tables up to +724


def verify_tail(row, cand_exe, osecs, nsecs, rows, oins):
    """Switch tables VC5 places after a function's code (refs masked past the row's end).
    Table starts = every address the orig code references in [va+size, va+size+TAIL]. From each:
    a run of dwords pointing into the function is a jump table (compared as offsets); otherwise a
    byte index table, up to the next table start or while its bytes index the jump table."""
    key = (row["name"], cand_exe)
    if key in _TAIL_OK:
        return _TAIL_OK[key]
    va, sz, cva = row["va"], row["size"], row["cand_va"]
    starts = sorted({int(x, 16) - va for _, _, t in oins for x in re.findall(r"\[[^\]]*0x([0-9a-f]{5,8})\]", t)
                     if sz <= int(x, 16) - va <= sz + TAIL})
    ob = read_bytes(ORIG, osecs, va + sz, TAIL + 4096) or read_bytes(ORIG, osecs, va + sz, TAIL + 512) or b""   # long tables (51EFA0: 860 B)
    nb = read_bytes(cand_exe, nsecs, cva + sz, TAIL + 4096) or read_bytes(cand_exe, nsecs, cva + sz, TAIL + 512) or b""
    res, total, jlen = (True, ""), 0, 0
    for i, st in enumerate(starts):
        k, run = st - sz, 0
        while k + 4 <= len(ob) and va <= struct.unpack_from("<I", ob, k)[0] < va + sz:
            if k + 4 > len(nb):
                res = (False, f"jump table at +{sz + st - sz:#x} runs past the bytes read from the candidate"); break
            v, w = struct.unpack_from("<I", ob, k)[0], struct.unpack_from("<I", nb, k)[0]
            if w - cva != v - va:
                res = (False, f"jump table entry at +{sz + k:#x}: orig -> +{v - va:#x}, cand -> +{w - cva:#x}")
                break
            k += 4; run += 1
        if run:
            jlen = max(jlen, run); total += 4 * run
            continue
        end = (starts[i + 1] - sz) if i + 1 < len(starts) else len(ob)
        while k < end and k < len(ob) and (i + 1 < len(starts) or not jlen or ob[k] < jlen):
            if ob[k] != nb[k]:
                res = (False, f"index table byte at +{sz + k:#x}: {ob[k]:#04x} vs {nb[k]:#04x}")
                break
            k += 1; total += 1
        if not res[0]:
            break
    # code addresses past the end (push/mov of a tiny callback placed after the function): compare its
    # bytes up to and including the first ret
    code = sorted({int(x, 16) - va for _, _, t in oins for x in re.findall(r"(?<![\[+])0x([0-9a-f]{5,8})(?![^\[]*\])", t)
                   if sz <= int(x, 16) - va <= sz + TAIL} - set(starts)
                  - {r["va"] - va for r in rows})          # another row's own address: resolved as that row
    for st in code if res[0] else []:
        k = st - sz
        body = ob[k:k + 64]
        m = re.search(rb"\xc3|\xc2..", body, re.S)
        n = (m.end() if m else len(body))
        if body[:n] != nb[k:k + n]:
            res = (False, f"code at +{st:#x} (referenced past the end) differs: {body[:n].hex()} vs {nb[k:k + n].hex()}")
        total += n
    if res[0]:
        res = (True, f"tables/code {total} B from {len(starts)}+{len(code)} ref(s)")
    _TAIL_OK[key] = res
    return res
IAT_STATS = {"old_masked": 0, "same_import": 0, "refused": []}


def run(*a):
    return subprocess.run(list(a), capture_output=True, text=True).stdout


def sections(exe):
    secs = []
    for line in run("objdump", "-h", exe).splitlines():
        m = re.match(r"\s*\d+\s+(\S+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)\s+([0-9a-f]+)", line)
        if m:
            secs.append((m.group(1), int(m.group(2), 16), int(m.group(3), 16), int(m.group(5), 16)))
    return secs


def va_to_off(secs, va):
    for name, size, vma, off in secs:
        if vma <= va < vma + size:
            return off + (va - vma)
    return None


_FILE = {}


def read_bytes(exe, secs, va, n):
    off = va_to_off(secs, va)
    if off is None:
        return None
    if exe not in _FILE or _FILE[exe][0] != os.path.getmtime(exe):
        with open(exe, "rb") as f:
            _FILE[exe] = (os.path.getmtime(exe), f.read())
    return _FILE[exe][1][off:off + n]


_DIS = {}
SWEEP = True      # False: always one objdump per function (same decode; the sliced path is only taken when it agrees)
DIS_STATS = {"sliced": 0, "fallback": 0}


def disasm(exe, start, stop):
    """Instructions of [start, stop). Sliced from one whole-.text disassembly per image when that
    sweep has an instruction boundary exactly at start (same decode as a per-function objdump);
    otherwise a per-function objdump."""
    import bisect
    key = (os.path.abspath(exe), os.path.getmtime(exe))
    if not SWEEP and key not in _DIS:        # try.py on a few functions: the sweep of two whole images cost 30 % of a run
        DIS_STATS["fallback"] += 1
        return _disasm_run(exe, start, stop)
    if key not in _DIS:
        allins = _orig_cache_load(exe, key)
        if allins is None:
            secs = [x for x in sections(exe) if x[0] == ".text"]
            allins = _disasm_run(exe, secs[0][2], secs[0][2] + secs[0][1]) if secs else []
            _orig_cache_save(exe, key, allins)
        _DIS[key] = ([a for a, _, _ in allins], allins)
    addrs, allins = _DIS[key]
    i = bisect.bisect_left(addrs, start)
    if i < len(addrs) and addrs[i] == start:
        j = bisect.bisect_left(addrs, stop, i)
        if j == i or allins[j - 1][0] + len(allins[j - 1][1]) <= stop:   # last insn must not overrun
            DIS_STATS["sliced"] += 1
            return allins[i:j]
    DIS_STATS["fallback"] += 1
    return _disasm_run(exe, start, stop)


def sweep_from(exe, start, limit):
    """instructions from start on, only whole ones inside [start, start + limit), out of the sweep in memory; None without one"""
    import bisect
    key = (os.path.abspath(exe), os.path.getmtime(exe))
    if key not in _DIS:
        return None
    addrs, allins = _DIS[key]
    i = bisect.bisect_left(addrs, start)
    if i == len(addrs) or addrs[i] != start:
        return None
    j = bisect.bisect_left(addrs, start + limit, i)
    return allins[i:j - 1]                      # the last one may reach past the limit


def _orig_cache_path(exe):
    return ver.build("orig_disasm.pickle")


def _orig_cache_load(exe, key):
    """the original exe never changes: its whole-.text disassembly is kept on disk between runs"""
    if os.path.abspath(exe) != ORIG:
        return None
    import pickle
    try:
        with open(_orig_cache_path(exe), "rb") as f:
            k, allins = pickle.load(f)
        return allins if k == (key[1], os.path.getsize(exe)) else None
    except (OSError, EOFError, pickle.UnpicklingError, ValueError):
        return None


def _orig_cache_save(exe, key, allins):
    if os.path.abspath(exe) != ORIG or not allins:
        return
    import pickle
    p = _orig_cache_path(exe)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = f"{p}.{os.getpid()}"
        with open(tmp, "wb") as f:
            pickle.dump(((key[1], os.path.getsize(exe)), allins), f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, p)                      # atomic: parallel workers never read a half file
    except OSError:
        pass


def _disasm_run(exe, start, stop):
    ins = []
    for line in run("objdump", "-d", "-M", "intel",
                    f"--start-address={hex(start)}", f"--stop-address={hex(stop)}", exe).splitlines():
        if ":" not in line:
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        m = re.match(r"\s*([0-9a-f]+):", parts[0])
        if not m:
            continue
        try:
            bs = bytes.fromhex(parts[1].strip().replace(" ", ""))
        except ValueError:
            continue
        text = parts[2].strip() if len(parts) > 2 else ""
        addr = int(m.group(1), 16)
        # objdump wraps long instructions: >7 bytes spill onto a continuation
        # line (address + bytes, no mnemonic). Merge it back so the full
        # disp32/imm32 stays intact for address masking.
        if not text and ins and addr == ins[-1][0] + len(ins[-1][1]):
            ins[-1] = (ins[-1][0], ins[-1][1] + bs, ins[-1][2])
            continue
        ins.append((addr, bs, text))
    return ins


AMBIGUOUS = {}


def parse_map(exe):
    """name -> va from the LINK 5.10 .map 'Publics by Value' section."""
    mapfile = re.sub(r"\.exe$", ".map", exe)
    syms = {}
    try:
        with open(mapfile, encoding="latin1") as f:
            for line in f:
                m = re.match(r"\s*\d+:[0-9a-f]+\s+(\S+)\s+([0-9a-f]{8})\b", line)
                if m:
                    if syms.get(m.group(1), int(m.group(2), 16)) != int(m.group(2), 16):
                        AMBIGUOUS.setdefault(exe, set()).add(m.group(1))     # same static name in several files
                    syms[m.group(1)] = int(m.group(2), 16)
                    if m.group(1).startswith("_$E"):      # dynamic initialisers: every file has its own _$E1
                        syms[m.group(1) + "@" + line.split()[-1].rsplit(".", 1)[0]] = int(m.group(2), 16)
    except FileNotFoundError:
        raise SystemExit("map file not found: " + mapfile)
    _EXE_OF[id(syms)] = (syms, exe)
    return syms


_EXE_OF = {}


def static_sym(syms, sub):
    """Row symbol `static:NAME@FUNC` (O10c 4457E0, 2026-12-23): a file static, which LINK's .map does not list. FUNC is a
    public function of the same file that uses it. Its object file names the static (`NAME$S<number>`, the number changes
    with the file) in a relocation; the linked image has the address at that place. All uses in FUNC must agree."""
    import objrel
    # a function-local static is `static:_?NAME@?1??FUNC...@4..@?FUNC` (E1d 560290): its own name holds @, so split at the last @?
    name, func = sub[7:].rsplit("@?", 1) if "@?" in sub else sub[7:].split("@", 1)
    func = "?" + func if "@?" in sub else func
    exe = _EXE_OF.get(id(syms), (None, None))[1]
    if func not in syms or not exe:
        raise SystemExit("candidate symbol not found: " + func)
    secs, found = sections(exe), set()
    for k, sy, add, ty in objrel.fields_at(exe, func, 0, 1 << 20) or []:
        if ty == 6 and re.fullmatch(re.escape(name) + r"\$S\d+", sy):
            b = read_bytes(exe, secs, syms[func] + k, 4)
            found.add((sy, (struct.unpack("<I", b)[0] - add) & 0xFFFFFFFF))
    if len(found) != 1:
        raise SystemExit(f"candidate symbol not found: {sub} ({len(found)} statics of that name)")
    return found.pop()


def find_cand_sym(syms, sub):
    """Exact .map name (with or without the leading underscore of C names); anything else is an error."""
    if sub.startswith("static:"):
        return static_sym(syms, sub)
    if (sub.startswith("_$E") and sub.split("@")[0] + "@tried" in syms     # try.py: the file under test
            and sub.split("@")[1:] in ([], [os.environ.get("U9_TRIED")])):  # ... and only its own rows (TE 2026-12-23)
        return sub, syms[sub.split("@")[0] + "@tried"]
    for n in (sub, "_" + sub):
        if n in syms:
            return n, syms[n]
    near = [n for n in syms if sub in n][:3]
    raise SystemExit("candidate symbol not found: " + sub + (f" (did you mean {near}?)" if near else ""))


def check_unique(rows):
    """No two func rows may check the same candidate symbol or VA, and no row of any kind may name a candidate
    symbol that another row uses for a DIFFERENT original VA (review Dec 15 F5: a bss/data alias row let a read
    of the wrong global mask as equal). Rows at the same original VA may share a symbol (operator delete)."""
    seen, dup = {}, []
    for r in rows:
        if r["kind"] != "func" or "cand_va" not in r:
            continue
        for key in (("sym", r["cand_name"]), ("va", r["cand_va"])):
            if key in seen and seen[key] != r["name"]:
                dup.append(f"{seen[key]} and {r['name']} share cand {key[0]} {key[1]}")
            seen.setdefault(key, r["name"])
    names = {}                     # review Dec 15 F12: results are keyed by name, so func names must be unique
    for r in rows:
        if r["kind"] == "func":
            o = names.setdefault(r["name"], r)
            if o is not r and o["va"] != r["va"]:
                dup.append(f"func name {r['name']} used at {o['va']:X} and {r['va']:X}")
    at = {}
    for r in rows:
        if r.get("cand_name") is None:
            continue
        o = at.setdefault(r["cand_name"], r)
        if o is not r and o["va"] != r["va"]:
            dup.append(f"{o['kind']} {o['name']} @{o['va']:X} and {r['kind']} {r['name']} @{r['va']:X} share cand sym {r['cand_name']}")
    return dup


class Resolver:
    """va -> (row_index, offset) over symbol ranges. Same answers as a linear scan: the containing
    entry with the largest va wins; at equal va the later entry in (va, stubs-first) order wins.
    Bisect, then scan back only as far as the largest entry size allows."""
    def __init__(self, entries):
        # entries: list of (va, size, row_index, kind)
        self.entries = sorted(entries, key=lambda e: (e[0], 0 if len(e) > 3 and e[3] == "stub" else 1))
        self.vas = [e[0] for e in self.entries]
        self.span = max((max(e[1], 1) for e in self.entries), default=1) + TAIL

    def _back(self, a):
        import bisect
        i = bisect.bisect_right(self.vas, a) - 1
        while i >= 0 and a - self.entries[i][0] <= self.span:
            yield self.entries[i]
            i -= 1

    def resolve(self, a):
        for va, size, idx, *_ in self._back(a):
            if a < va + max(size, 1):
                return idx, a - va
        return None

    def resolve_ext(self, a):
        # nearest preceding symbol, allowing one-past-end / small overshoot
        # (array-end loop bounds like table+count that land at va+size or just beyond)
        for va, size, idx, *_ in self._back(a):
            if a - va <= max(size, 1) + 64:
                return idx, a - va
        return None

    def resolve_tail(self, a):
        # tables further behind a function (verify_tail then compares their contents)
        return [(idx, a - va) for va, size, idx, *_ in self._back(a) if size > 0 and size < a - va <= size + TAIL]

    def resolve_next(self, a, maxd=0x10000):
        # sym-N: an address BEFORE a symbol (vals[i-1] over a global array, arr[i-0x1f40]).
        # Every following entry within maxd, as (row, negative offset); the caller keeps only one
        # that names the original's exact address, which a layout coincidence will not.
        import bisect
        i = bisect.bisect_right(self.vas, a)
        out = []
        while i < len(self.entries) and self.entries[i][0] - a <= maxd:
            va, size, idx, *_ = self.entries[i]
            out.append((idx, a - va)); i += 1
        return out

    def resolve_all(self, a):
        # every (row, offset) interpretation: a within [va, va+size+64].
        # Lets an address mask when orig and cand share ANY common symbol+offset,
        # e.g. a one-past-end bound that coincides with another symbol's start in
        # the compact candidate layout but is a genuine array end in orig.
        return [(idx, a - va) for va, size, idx, *_ in self._back(a) if a - va <= max(size, 1) + 64]


def load_manifest(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 5:
                continue
            kind, name, va, size, cand = parts[0], parts[1], int(parts[2], 16), int(parts[3]), parts[4]
            rows.append(dict(kind=kind, name=name, va=va, size=size, cand=cand))
    return rows


def op_size(text):
    m = re.search(r"\b(BYTE|WORD|DWORD|FWORD|QWORD|TBYTE) PTR", text)
    if m:
        return {"BYTE": 1, "WORD": 2, "DWORD": 4, "FWORD": 6, "QWORD": 8, "TBYTE": 10}[m.group(1)]
    return 4


def rel_disp_len(bs):
    if bs[0] == 0x0F and len(bs) > 1 and (bs[1] & 0xF0) == 0x80:
        return 4
    if bs[0] in (0xE8, 0xE9):
        return 4
    if bs[0] in (0xEB, 0xE3, 0xE0, 0xE1, 0xE2) or 0x70 <= bs[0] <= 0x7F:
        return 1
    return None


def mask_addr_bytes(ob, nb, addr_o, addr_n):
    """Zero the 4-byte little-endian address in each; return masked pair or None."""
    ov = struct.pack("<I", addr_o)
    nv = struct.pack("<I", addr_n)
    if ov in ob and nv in nb:
        return ob.replace(ov, b"\x00" * 4), nb.replace(nv, b"\x00" * 4)
    return None


def same_key(ro, rn, rows):
    """Both resolutions name the same ORIGINAL address (row va + offset). Two manifest
    rows may alias one original address (e.g. FUN_007108e0 and operator delete)."""
    return bool(ro and rn) and rows[ro[0]]["va"] + ro[1] == rows[rn[0]]["va"] + rn[1]


NEG_STATS = {"confirmed": 0, "refused": []}
RELOC_STATS = {"checked": 0, "bad": []}
CONST_STATS = {"checked": 0, "bad": [], "unset": []}
_SYMVA = {}


LIT_STATS = {"checked": 0}
_SECS = {}


def _secs(exe):
    if exe not in _SECS:
        _SECS[exe] = sections(exe)
    return _SECS[exe]


def reloc_check(row, na, nb, oa, ob, cand_exe, rows, nt=""):
    """Review 2026-12-22: the candidate side of every masked operand, read from the object file instead of guessed
    from addresses. For each relocation inside the instruction whose symbol has a manifest row, the original's
    field must be that row's address + addend (call/jmp: its target). Returns a text when it is not.
    Symbols without a row (literals, statics, labels) say nothing here: the address rules decide as before."""
    import objrel
    if id(rows) not in _SYMVA:
        _SYMVA.clear()
        _SYMVA[id(rows)] = d = {}
        for r in rows:
            if r.get("cand_name"):
                d.setdefault(r["cand_name"], set()).add(r["va"])
    fl = objrel.fields_at(cand_exe, row.get("cand_name") or "", na - row["cand_va"], len(nb))
    for k, sym, add, ty in fl or []:
        vas = _SYMVA[id(rows)].get(sym)
        if not vas and ty == 6 and sym.startswith(("$SG", "$T", "??_C@", "__real@")) and k + 4 <= len(ob) and len(ob) == len(nb):
            # a compiler-made literal (string, float): whatever rule masks its address, the CONTENT must be the original's.
            # (Before, a literal that landed the same distance behind a row in both images masked without a look at it.)
            ao, an = struct.unpack_from("<I", ob, k)[0], struct.unpack_from("<I", nb, k)[0]
            osecs, nsecs = _secs(ORIG), _secs(cand_exe)
            if sym.startswith(("$T", "__real@")):
                n = 8 if re.search(r"QWORD PTR", nt) else 4
                a, b = read_bytes(ORIG, osecs, ao, n), read_bytes(cand_exe, nsecs, an, n)
            else:
                a, b = read_bytes(ORIG, osecs, ao, 512), read_bytes(cand_exe, nsecs, an, 512)
                if a and b and b"\0" in b:
                    n = b.index(b"\0") + 1
                    a, b = a[:n], b[:n]
            LIT_STATS["checked"] += 1
            if a != b:
                return f"literal {sym}{add:+d} differs: original {(a or b'')[:24]!r} at {ao:#x}, ours {(b or b'')[:24]!r}"
            continue
        if not vas or k + 4 > len(ob) or len(ob) != len(nb):
            continue
        RELOC_STATS["checked"] += 1
        f = struct.unpack_from("<I", ob, k)[0]
        got = (oa + k + 4 + f) & 0xFFFFFFFF if ty == 0x14 else f
        if not any((va + add) & 0xFFFFFFFF == got for va in vas):
            return f"original has {got:#x}, ours names {sym}{add:+d} = {'/'.join(f'{(va + add) & 0xFFFFFFFF:#x}' for va in sorted(vas))}"
    return None


def reloc_names(row, na, nb, ao, cand_exe, rows):
    """True only when the candidate's object file says that this instruction's one absolute operand is a symbol whose row,
    plus the addend, is exactly the original address `ao` (O5l 541E60: end pointer of a loop over a member of g_wv[4],
    which in the original lies in the next global's row and in our layout in an unrelated one)."""
    import objrel
    rel = [(s, a) for _, s, a, ty in objrel.fields_at(cand_exe, row.get("cand_name") or "", na - row["cand_va"], len(nb)) or [] if ty == 6]
    if len(rel) != 1:
        return False
    vas = {r["va"] for r in rows if r.get("cand_name") == rel[0][0]}
    return len(vas) == 1 and (vas.pop() + rel[0][1]) & 0xFFFFFFFF == ao


def neg_key(ao, an, nres, rows, ctx=None):
    """sym-N: a candidate entry after `an` whose original address minus the same distance is `ao`.
    Review 2026-12-22: in the candidate's compact layout that happens by chance too (a store to the wrong global
    passed, and float literals skipped their value compare), so the candidate's object file must confirm it:
    ctx = (cand_exe, func row, insn va, insn bytes); the relocation there has to be that symbol with that addend.
    MCHECK_NEG=loose gives the old behaviour."""
    for rn in nres.resolve_next(an):
        if rows[rn[0]]["va"] + rn[1] == ao:
            if ctx is None or os.environ.get("MCHECK_NEG") == "loose":
                return rn
            import objrel
            exe, row, na, nb = ctx
            rel = objrel.reloc_at(exe, row.get("cand_name") or "", na - row["cand_va"], len(nb))
            want = rows[rn[0]].get("cand_name")
            if rel and want and any(s == want and add == rn[1] for s, add in rel):
                NEG_STATS["confirmed"] += 1
                return rn
            NEG_STATS["refused"].append(f"{row['name']}@{na:x} {ao:#x}: {rows[rn[0]]['name']}{rn[1]:+d} not in the object "
                                        f"({'no object' if rel is None else rel})")
    return None


_EH_IMG = {}


def eh_image(exe):
    import eh
    key = (os.path.abspath(exe), os.path.getmtime(exe))
    if key not in _EH_IMG:
        _EH_IMG[key] = eh.Image(exe)
    return _EH_IMG[key]


def eh_check(row, cand_exe, ores, nres, rows):
    """(None, "") if the original has no /GX frame; else (ok, detail, push_o, push_n)
    after comparing the full EH structure (eh.compare)."""
    import eh
    oimg, nimg = eh_image(ORIG), eh_image(cand_exe)
    fo = eh.frame_of(oimg, row["va"])
    if not fo:
        return None, "", None, None
    fn = eh.frame_of(nimg, row["cand_va"])
    if not fn:
        return False, "candidate has no /GX frame", fo.push_at, None

    def same_ref(ao, an):
        return same_key(ores.resolve(ao), nres.resolve(an), rows)
    ok, detail = eh.compare(oimg, nimg, fo, fn, same_ref)
    return ok, detail, fo.push_at, fn.push_at


def literal_equal(ro, rn, ao, an, rows, osecs, nsecs, cand_exe):
    """Set 6 Q2 (rule 199): without /Gf, VC5 string literals get no name in the .map, so a ??_C@ literal row cannot
    be found in the candidate. Mask such a reference only when the original names the START of a ??_C@ row whose
    candidate symbol is missing, the candidate address lies in no known symbol, and both NUL-terminated strings
    are byte-identical."""
    if not ro or rn or ro[1] != 0:
        return False
    r = rows[ro[0]]
    if not r["cand"].startswith("??_C@") or r.get("cand_va", -1) not in (-1, None):
        return False
    ob, nb = read_bytes(ORIG, osecs, ao, 512), read_bytes(cand_exe, nsecs, an, 512)
    if ob is None and nb is None and r["cand"].startswith("??_C@_00A@"):
        # "" stands in .bss (E1d 4468E0): neither file holds bytes for it, both are zero. Our reference must be the literal itself.
        return parse_map(cand_exe).get("??_C@_00A@?$AA@") == an
    if not ob or not nb or b"\0" not in ob:
        return False
    s = ob[:ob.index(b"\0") + 1]
    return nb[:len(s)] == s


def compare_func(row, oins, nins, ores, nres, osecs, nsecs, cand_exe, rows, verbose):
    name = row["name"]
    # Import Address Table range — call [ds:0x74xxxx] are IAT entries
    IAT_RANGE = iat_range()
    def in_iat(a):
        return IAT_RANGE[0] <= a < IAT_RANGE[1]

    if row["size"] <= 0:
        print(f"FAIL {name}: size {row['size']} (a 0-byte compare proves nothing; is this a stub row?)")
        return False
    ocov = sum(len(b) for _, b, _ in oins)
    ncov = sum(len(b) for _, b, _ in nins)
    if ocov != row["size"] or ncov != row["size"]:
        print(f"FAIL {name}: byte coverage orig {ocov} cand {ncov}, expected {row['size']}")
        return False
    if len(oins) != len(nins):
        print(f"FAIL {name}: instruction count {len(oins)} vs {len(nins)}")
        if verbose:
            for i in range(max(len(oins), len(nins))):
                o = oins[i] if i < len(oins) else None
                n = nins[i] if i < len(nins) else None
                ot = f"{o[0]:x}: {o[1].hex():<14} {o[2]}" if o else ""
                nt = f"{n[0]:x}: {n[1].hex():<14} {n[2]}" if n else ""
                print(f"  {ot:<52} | {nt}")
        return False
    masked = 0
    eh_ok, eh_detail, eh_po, eh_pn = eh_check(row, cand_exe, ores, nres, rows)
    for (oa, ob, ot), (na, nb, nt) in zip(oins, nins):
        if ob == nb:
            continue
        done = False
        if os.environ.get("MCHECK_RELOC") != "off":
            bad = reloc_check(row, na, nb, oa, ob, cand_exe, rows, nt)
            if bad:
                RELOC_STATS["bad"].append(f"{name} @{oa:x}: {bad}")
                if os.environ.get("MCHECK_RELOC") != "warn":       # full build 2026-12-22: 88,129 operands, 0 mismatches
                    print(f"FAIL {name} @{oa:x}: {bad} (object relocation)")
                    print(f"  orig: {ot}")
                    print(f"  ours: {nt}")
                    return False
        # (0) /GX prologue `push <handler thunk>`: placement-dependent, masked only when
        #     the whole EH structure (FuncInfo, unwind/try maps, funclet code) matches
        if eh_ok is not None and oa == eh_po and na == eh_pn:
            if not eh_ok:
                print(f"FAIL {name} @{oa:x}: EH structure differs: {eh_detail}")
                return False
            masked += 1
            continue
        # (a) absolute memory operand  ds:0x...
        mo = re.search(r"ds:0x([0-9a-f]+)", ot)
        mn = re.search(r"ds:0x([0-9a-f]+)", nt)
        if mo and mn and len(ob) == len(nb):
            ao, an = int(mo.group(1), 16), int(mn.group(1), 16)
            # IAT entries — mask unconditionally (linker assigns different addresses)
            if in_iat(ao) or in_iat(an):
                mk = mask_addr_bytes(ob, nb, ao, an)
                if mk and mk[0] == mk[1]:
                    IAT_STATS["old_masked"] += 1
                    io, inn = iat_map(ORIG).get(ao), cand_import(cand_exe, an)
                    if io and io == inn:            # both slots name the same dll!function
                        IAT_STATS["same_import"] += 1
                        masked += 1
                        done = True
                        continue
                    # else fall through: masked only as a manifest symbol or equal-valued constant
                    IAT_STATS["refused"].append(f"{name}@{oa:x} {ao:#x}={io} vs {an:#x}={inn}")
            ro, rn = ores.resolve(ao), nres.resolve(an)
            if rn and not ro:
                # 2026-12-22 (O1j 5CED80, O2i 423D90 42BEA0 42C2A0, O2l): a float literal that lands inside the size of a row in OUR
                # layout is not that row. The object file names the operand: a compiler-made constant without a row is anonymous
                # on our side too, and the value compare below decides.
                import objrel
                rel = objrel.reloc_at(cand_exe, row.get("cand_name") or "", na - row["cand_va"], len(nb))
                if rel and all(sy.startswith(("$T", "__real@")) for sy, _ in rel):
                    LIT_STATS["renamed"] = LIT_STATS.get("renamed", 0) + 1
                    rn = None
            if not same_key(ro, rn, rows):
                nk = neg_key(ao, an, nres, rows, (cand_exe, row, na, nb))
                if nk:
                    ro = rn = nk
            sz = op_size(ot)
            if same_key(ro, rn, rows):
                mk = mask_addr_bytes(ob, nb, ao, an)
                if mk and mk[0] == mk[1]:
                    kind = rows[ro[0]]["kind"]
                    if kind == "data":
                        obytes = read_bytes(ORIG, osecs, ao, sz)
                        nbytes = read_bytes(cand_exe, nsecs, an, sz)
                        if obytes != nbytes:
                            print(f"FAIL {name} @{oa:x}: masked ref values differ {obytes!r} vs {nbytes!r}")
                            return False
                    elif kind == "bss" and any(n == ".rdata" and v <= ao < v + s_ for n, s_, v, _ in osecs) \
                            and re.match(r"f|cmp|add|sub|imul|and|or|test", ot):
                        # review 2026-12-22: a bss row laid over a CONSTANT of the original (.rdata) hides its value:
                        # `const float k = 2.0f` with a bss row passed where the original reads 0.5f. Arithmetic on an
                        # absolute .rdata operand reads a number, never a relocated pointer, so the values must agree.
                        obytes = read_bytes(ORIG, osecs, ao, sz)
                        nbytes = read_bytes(cand_exe, nsecs, an, sz)
                        CONST_STATS["checked"] += 1
                        if obytes != nbytes:
                            unset = nbytes is None or not any(nbytes)
                            CONST_STATS["unset" if unset else "bad"].append(
                                f"{name} @{oa:x}: {rows[ro[0]]['name']} original {obytes.hex() if obytes else None}, ours {nbytes.hex() if nbytes else None}")
                            if not unset and os.environ.get("MCHECK_CONST") != "loose":
                                print(f"FAIL {name} @{oa:x}: constant {rows[ro[0]]['name']} has another value: original {obytes.hex()}, ours {nbytes.hex()}")
                                return False
                    masked += 1
                    done = True
            elif literal_equal(ro, rn, ao, an, rows, osecs, nsecs, cand_exe):
                mk = mask_addr_bytes(ob, nb, ao, an)
                if mk and mk[0] == mk[1]:
                    masked += 1
                    done = True
            elif not ro and not rn:
                # anonymous constant (e.g. float literal in .rdata): Phase 0 value model
                obytes = read_bytes(ORIG, osecs, ao, sz)
                nbytes = read_bytes(cand_exe, nsecs, an, sz)
                if obytes is not None and nbytes is not None and obytes == nbytes:
                    mk = mask_addr_bytes(ob, nb, ao, an)
                    if mk and mk[0] == mk[1]:
                        masked += 1
                        done = True
        # (a2) two addresses in one instruction, `mov ds:A,B`: BOTH must name the same original address
        if not done and mo and mn and len(ob) == len(nb):
            bo, bn = re.search(r",0x([0-9a-f]{5,8})$", ot.strip()), re.search(r",0x([0-9a-f]{5,8})$", nt.strip())
            if bo and bn:
                pa = (int(mo.group(1), 16), int(mn.group(1), 16)); pb = (int(bo.group(1), 16), int(bn.group(1), 16))
                if all(same_key(ores.resolve(x), nres.resolve(y), rows) for x, y in (pa, pb)):
                    m1 = mask_addr_bytes(ob, nb, *pa)
                    m2 = m1 and mask_addr_bytes(m1[0], m1[1], *pb)
                    if m2 and m2[0] == m2[1]:
                        masked += 1
                        done = True
        # (b) address immediate (mov/add/cmp/lea/push ... ,0x...)
        if not done:
            io = re.findall(r"0x([0-9a-f]{5,8})", ot)
            inn = re.findall(r"0x([0-9a-f]{5,8})", nt)
            if io and inn and len(ob) == len(nb):
                for so, sn in zip(io, inn):
                    ao, an = int(so, 16), int(sn, 16)
                    if ao == an:
                        continue
                    ro, rn = ores.resolve(ao), nres.resolve(an)
                    exact_diff = bool(ro and rn) and not same_key(ro, rn, rows)
                    if literal_equal(ro, rn, ao, an, rows, osecs, nsecs, cand_exe):
                        mk = mask_addr_bytes(ob, nb, ao, an)
                        if mk and mk[0] == mk[1]:
                            masked += 1
                            done = True
                            break
                    if not (same_key(ro, rn, rows)):
                        ro, rn = ores.resolve_ext(ao), nres.resolve_ext(an)
                    if not (same_key(ro, rn, rows)):
                        nk = neg_key(ao, an, nres, rows, (cand_exe, row, na, nb))
                        if nk:
                            ro = rn = nk
                    if not (same_key(ro, rn, rows)):
                        common = set(ores.resolve_all(ao)) & set(nres.resolve_all(an))
                        if not common:
                            common = {c for c in set(ores.resolve_tail(ao)) & set(nres.resolve_tail(an)) if rows[c[0]]["kind"] == "func" and rows[c[0]]["name"] == name}
                        if common:
                            ro = rn = next(iter(common))
                    if exact_diff and same_key(ro, rn, rows):
                        # review Dec 15 F6: both sides named a symbol exactly, and different ones; a fallback
                        # (overshoot, sym-N, common interpretation) made them equal
                        # Allowed only as one past the end of an array (a loop bound like tab + n, whose original
                        # address is where the next global starts); 2026-12-15 build: the only 2 cases were that.
                        if not (ro[1] == rows[ro[0]]["size"] >= 8):
                            ends = [c for c in set(ores.resolve_all(ao)) & set(nres.resolve_all(an))
                                    if c[1] == rows[c[0]]["size"] >= 8]
                            if ends:
                                ro = rn = ends[0]
                        if not (ro[1] == rows[ro[0]]["size"] >= 8) and not reloc_names(row, na, nb, ao, cand_exe, rows):
                            if os.environ.get("MCHECK_F6") != "loose":
                                ro = rn = None
                            print(f"F6 {name} {ao:#x} {an:#x} {rows[ro[0]]['name'] if ro else '-'}: different exact symbols, rejected", file=sys.stderr)
                    if same_key(ro, rn, rows):
                        mk = mask_addr_bytes(ob, nb, ao, an)
                        if mk and mk[0] == mk[1]:
                            r0 = rows[ro[0]]
                            if ro[1] >= max(r0["size"], 1) or rn[1] >= max(rows[rn[0]]["size"], 1):
                                TAIL_STATS.append((name, oa, r0["kind"], r0["name"], r0["size"], ro[1], rn[1], ot.split()[0]))
                                if r0["kind"] == "func":   # into the switch tables after a function
                                    tok, tdet = verify_tail(r0, cand_exe, osecs, nsecs, rows, oins)
                                    if not tok:
                                        print(f"FAIL {name} @{oa:x}: {r0['name']} {tdet}")
                                        return False
                            masked += 1
                            done = True
                            break
        # (c) relative call/jmp/jcc
        if not done:
            bo = re.match(r"(call|jmp|j\w+)\s+0x([0-9a-f]+)", ot)
            bn = re.match(r"(call|jmp|j\w+)\s+0x([0-9a-f]+)", nt)
            if bo and bn and len(ob) == len(nb):
                to, tn = int(bo.group(2), 16), int(bn.group(2), 16)
                ro, rn = ores.resolve(to), nres.resolve(tn)
                if same_key(ro, rn, rows):
                    dl = rel_disp_len(ob)
                    if dl and dl == rel_disp_len(nb):
                        mo2 = ob[:-dl] + b"\x00" * dl
                        mn2 = nb[:-dl] + b"\x00" * dl
                        if mo2 == mn2:
                            masked += 1
                            done = True
        if not done:
            print(f"FAIL {name} @{oa:x}: {ob.hex()} vs {nb.hex()}")
            print(f"  orig: {ot}")
            print(f"  ours: {nt}")
            if verbose:
                k = oins.index((oa, ob, ot))
                for j in range(max(0, k - 2), min(len(oins), k + 3)):
                    o, n = oins[j], nins[j]
                    mark = ">>" if j == k else "  "
                    print(f" {mark} {o[0]:x}: {o[1].hex():<14} {o[2]:<34} | {n[0]:x}: {n[1].hex():<14} {n[2]}")
            return False
    eh_note = f" ({eh_detail})" if eh_ok else ""
    print(f"PASS {name}: {row['size']} bytes, {len(oins)} insns, {masked} refs masked{eh_note}")
    return True


_COUNTERS = [(IAT_STATS, "old_masked"), (IAT_STATS, "same_import"), (NEG_STATS, "confirmed"), (RELOC_STATS, "checked"), (CONST_STATS, "checked"),
             (LIT_STATS, "checked"), (LIT_STATS, "renamed"), (DIS_STATS, "sliced"), (DIS_STATS, "fallback")]


def _counts():
    return [d.get(k, 0) for d, k in _COUNTERS]


_PART = None


def _call_part(x):
    return _PART(x)


def _forked(part, chunks):
    """part(chunk) for every chunk in MCHECK_JOBS (default: cores) child processes; the counts of a child are only its own
    additions, the parent adds them up"""
    global _PART
    import multiprocessing as mp
    _PART, jobs = part, int(os.environ.get("MCHECK_JOBS") or os.cpu_count() or 1)
    if jobs < 2 or len(chunks) < 2:
        # in one process the counters and lists already hold everything: hand back zero additions
        for c in chunks:
            r = part(c)
            yield r[0], r[1], r[2], [[] for _ in r[3]], [0] * len(r[4]), {}
        return
    with mp.get_context("fork").Pool(min(jobs, len(chunks))) as p:
        yield from p.imap(_call_part, chunks)


def main():
    sys.modules["mcheck"] = sys.modules[__name__]        # eh.py imports mcheck: the same module, not a second copy with its own disassembly
    if len(sys.argv) < 3:
        print("usage: mcheck.py <candidate.exe> <manifest.tsv> [-v]")
        return 2
    cand_exe = sys.argv[1]
    manifest = sys.argv[2]
    verbose = "-v" in sys.argv
    rows = load_manifest(manifest)
    osecs, nsecs = sections(ORIG), sections(cand_exe)
    syms = parse_map(cand_exe)

    # candidate va for each row
    unused = []
    for r in rows:
        if r["kind"] == "func" or r["kind"] == "data" or r["kind"] == "bss" or r["kind"] == "stub":
            if r["cand"].startswith("??_C@") and r["cand"] not in syms:
                r["cand_va"], r["cand_name"] = -1, None     # literal without /Gf: no .map name (literal_equal)
                continue
            if (ver.V != ver.BASE and r["kind"] in ("bss", "stub") and not r["cand"].startswith("static:")
                    and r["cand"] not in syms and "_" + r["cand"] not in syms):
                unused.append(r); continue            # older version: a name of the newer one that nothing uses there
            n, v = find_cand_sym(syms, r["cand"])
            r["cand_va"] = v
            r["cand_name"] = n

    if unused:
        print(f"{len(unused)} bss/stub rows left out, their names do not occur in this version's link: " + ", ".join(r["cand"] for r in unused[:12]))
        gone = set(map(id, unused)); rows[:] = [r for r in rows if id(r) not in gone]
    ores = Resolver([(r["va"], r["size"], i, r["kind"]) for i, r in enumerate(rows)])
    nres = Resolver([(r["cand_va"], r["size"], i, r["kind"]) for i, r in enumerate(rows)])

    for r in rows:
        if r.get("cand_name") in AMBIGUOUS.get(cand_exe, ()):
            print(f"AMBIGUOUS: {r['kind']} row {r['name']} @{r['va']:X} names {r['cand_name']}, which the map has at several "
                  f"addresses (a static with the same name in several files): the last one is used; rename the statics")
    dup = check_unique(rows)
    for d in dup:
        print("DUPLICATE:", d)
    if dup:
        raise SystemExit(f"{len(dup)} rows share a candidate symbol/VA: fix manifest.tsv")
    ok = True
    npass = nfail = 0
    # data content verification
    for r in rows:
        if r["kind"] != "data":
            continue
        ob = read_bytes(ORIG, osecs, r["va"], r["size"])
        nb = read_bytes(cand_exe, nsecs, r["cand_va"], r["size"])
        if ob is None or nb is None:
            print(f"FAIL data {r['name']}: unreadable (orig {ob is not None}, cand {nb is not None})")
            ok = False
            continue
        if ob != nb:
            diff = next((i for i in range(len(ob)) if ob[i] != nb[i]), None)
            print(f"FAIL data {r['name']}: {r['size']} bytes differ at +{diff:#x} "
                  f"(orig {ob[diff:diff+4].hex()} vs cand {nb[diff:diff+4].hex()})")
            ok = False
        else:
            print(f"PASS data {r['name']}: {r['size']} bytes identical")
            npass += 1

    # function comparison, on several cores: the rows in order, each part prints into a buffer, the parts are joined in order
    fr = [r for r in rows if r["kind"] == "func"]

    def part(rs):
        import contextlib, io
        b, e, res = io.StringIO(), io.StringIO(), []
        n0 = [len(TAIL_STATS), len(IAT_STATS["refused"]), len(NEG_STATS["refused"]), len(RELOC_STATS["bad"]), len(CONST_STATS["bad"]), len(CONST_STATS["unset"])]
        c0 = _counts()
        with contextlib.redirect_stdout(b), contextlib.redirect_stderr(e):
            for r in rs:
                oins = disasm(ORIG, r["va"], r["va"] + r["size"])
                nins = disasm(cand_exe, r["cand_va"], r["cand_va"] + r["size"])
                res.append(bool(compare_func(r, oins, nins, ores, nres, osecs, nsecs, cand_exe, rows, verbose)))
        lists = [TAIL_STATS, IAT_STATS["refused"], NEG_STATS["refused"], RELOC_STATS["bad"], CONST_STATS["bad"], CONST_STATS["unset"]]
        return b.getvalue(), e.getvalue(), res, [l[n:] for l, n in zip(lists, n0)], [y - x for x, y in zip(c0, _counts())], dict(_TAIL_OK)

    if fr:
        disasm(ORIG, fr[0]["va"], fr[0]["va"] + fr[0]["size"]); disasm(cand_exe, fr[0]["cand_va"], fr[0]["cand_va"] + fr[0]["size"])   # both sweeps before the fork
        DIS_STATS.update(sliced=0, fallback=0)
    for txt, err, res, lists, cnt, tails in _forked(part, [fr[i:i + 250] for i in range(0, len(fr), 250)]):
        sys.stdout.write(txt); sys.stderr.write(err)
        npass += sum(res); nfail += len(res) - sum(res); ok &= all(res)
        for l, x in zip([TAIL_STATS, IAT_STATS["refused"], NEG_STATS["refused"], RELOC_STATS["bad"], CONST_STATS["bad"], CONST_STATS["unset"]], lists):
            l += x
        for (d, k), v in zip(_COUNTERS, cnt):
            d[k] = d.get(k, 0) + v
        _TAIL_OK.update(tails)

    st = IAT_STATS
    print(f"IAT refs: {st['old_masked']} in the IAT range, {st['same_import']} name the same import"
          f" in both images, {len(st['refused'])} do not")
    from collections import Counter
    for pair, k in sorted(Counter(r.split(" ", 1)[1] for r in st["refused"]).items()):
        print(f"  IAT-range ref left to symbol/value masking: {k}x {pair}")
    print(f"sym-N refs: {NEG_STATS['confirmed']} confirmed by the object's relocation, {len(NEG_STATS['refused'])} refused")
    for x in NEG_STATS["refused"][:40]:
        print("  sym-N refused:", x)
    print(f"relocation cross-check: {LIT_STATS['checked']} literals compared by content; {RELOC_STATS['checked']} operands with a row, {len(RELOC_STATS['bad'])} differ"
          + (" (warning only: MCHECK_RELOC=warn)" if os.environ.get("MCHECK_RELOC") == "warn" else ""))
    for x in RELOC_STATS["bad"][:60]:
        print("  RELOC:", x)
    print(f"constants under a bss row (.rdata, arithmetic operand): {CONST_STATS['checked']} read, {len(CONST_STATS['bad'])} with another value, "
          f"{len(CONST_STATS['unset'])} where ours is zero/uninitialised (value not reproduced; not counted as a failure)")
    for x in CONST_STATS["bad"][:40] + CONST_STATS["unset"][:12]:
        print("  CONST:", x)
    if os.environ.get("MCHECK_TAIL"):
        from collections import Counter
        print(f"TAIL masks (offset >= row size): {len(TAIL_STATS)}")
        for (k, rn_, sz, oo), c in sorted(Counter((t[2], t[3], t[4], t[5] - t[4]) for t in TAIL_STATS).items()):
            print(f"  TAIL {c}x {k} {rn_} size {sz} +{oo} past end")
        for (fn, _), (tok, det) in sorted(_TAIL_OK.items()):
            print(f"  TABLES {fn}: {'ok' if tok else 'FAIL'} {det}")
    print(f"disasm: {DIS_STATS['sliced']} sliced from one sweep per image, {DIS_STATS['fallback']} per-function")
    print(f"\n=== {npass} passed, {nfail} failed ===")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
