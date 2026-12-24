"""Fix wrong function boundaries in index/functions.tsv by following control flow in the original bytes.

For each function flagged by bound_check.py (end / outjmp / overlap / midcall; not the rasterizer):
  trace = recursive descent from the entry: fall-through, jcc, jmp (not to a function start = tail call),
          switch tables (jmp [reg*4+T]); stop at ret, int3, tail jumps, calls to no-return functions.
  new end = end of the highest traced instruction.
  An index row B that starts inside the traced code:
     - B is a real entry (called directly, or its address is stored in data / used as an immediate)
         -> shared code: the function keeps ending at B (reported, not merged)
     - otherwise B is a piece of this function -> B.grouping = fragment
  A traced function that is called in its middle (midcall) gets a new row at that address only if the
  call target is not reached by this function's own flow (a real second entry).

Usage: uv run python boundfix.py            dry run: prints the planned changes
       uv run python boundfix.py --apply    writes index/functions.tsv (backup next to it: functions.tsv.bak)
"""
import os, sys, re, csv, json, struct, collections, bisect
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mcheck, capstone, fnindex
from progress import ASM_RANGE, CRT_START

secs = mcheck.sections(mcheck.ORIG)
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
t = [x for x in secs if x[0] == ".text"][0]; T0 = t[2]
TB = mcheck.read_bytes(mcheck.ORIG, secs, T0, CRT_START - T0)
ix = fnindex.load(); starts = sorted(ix)
entry_rows = {va for va, e in ix.items() if e["grouping"] not in ("eh", "fragment")}

# references: dwords in data sections (direct calls are collected in main)
data_refs = set()
for name, size, va, off in secs:
    if name.startswith(".text") or name == ".bss": continue
    b = mcheck.read_bytes(mcheck.ORIG, secs, va, size) or b""
    for j in range(0, len(b) - 3, 4): data_refs.add(struct.unpack_from("<I", b, j)[0])

NORET = set()
for l in open(os.path.join(HERE, "..", "work", "export", "funcs.jsonl")):
    d = json.loads(l)
    if d.get("noreturn"): NORET.add(int(d["addr"], 16))

def insn(a):
    o = a - T0
    for i in md.disasm(TB[o:o + 16], a): return i
    return None

def is_fn_start(a):
    """16-aligned and preceded by padding or a ret: looks like a separate function."""
    return a % 16 == 0 and T0 < a < CRT_START and TB[a - T0 - 1] in (0xCC, 0x90, 0xC3)

def follow(tg, va):
    if not (T0 < tg < CRT_START): return False
    if tg != va and tg % 16 == 0 and TB[tg - T0 - 1] == 0xCC: return False   # aligned after int3 padding: other function
    own = va <= tg < va + ix.get(va, {"size": 0})["size"]
    return own or not ((tg in entry_rows and tg != va) or in_real_body(tg, va) or is_fn_start(tg))

def trace(va):
    """addresses of instructions reached from va (intra-procedural)."""
    seen = {}; work = [va]
    while work:
        a = work.pop(); prev = None
        while a not in seen and T0 <= a < CRT_START:
            if a != va and a in REAL and (prev is None or prev == "call"): break   # another real function
            if TB[a - T0] == 0xCC: break                          # padding
            i = insn(a)
            if i is None: break
            seen[a] = i.size; m = i.mnemonic; op = i.op_str; prev = m
            if m in ("ret", "int3", "hlt"): break
            if m == "jmp":
                if op.startswith("0x"):
                    tg = int(op, 16)
                    if follow(tg, va): work.append(tg)
                else:
                    mt = re.match(r"dword ptr \[e\w\w\*4 \+ (0x[0-9a-f]+)\]", op)
                    if mt:
                        T = int(mt.group(1), 16); k = 0
                        while True:
                            x = mcheck.read_bytes(mcheck.ORIG, secs, T + 4 * k, 4)
                            v = struct.unpack("<I", x)[0] if x else 0
                            if not (va <= v < va + 0x40000) or k > 512: break
                            work.append(v); k += 1
                break
            if m.startswith("j") or m.startswith("loop"):
                if op.startswith("0x") and follow(int(op, 16), va): work.append(int(op, 16))
            if m == "call" and op.startswith("0x") and int(op, 16) in NORET: break
            a += i.size
    return seen

REAL = set()
def in_real_body(a, va):
    """a lies inside another real function's index extent (shared tail): do not follow."""
    k = bisect.bisect_right(starts, a) - 1
    if k < 0: return False
    b = starts[k]
    return b != va and b in REAL and a < b + ix[b]["size"]

def mid_insn(x, seen):
    """x lies strictly inside a traced instruction (a row Ghidra started at a wrong byte)."""
    return any(a < x < a + z for a, z in seen.items() if x - 16 < a < x)

def covers(x, seen):
    return x in seen or mid_insn(x, seen)

def real_entry(b, calls_into):
    return b in calls_into or b in data_refs or struct.pack("<I", b) in TB

def main():
    apply = "--apply" in sys.argv
    flagged = []
    for r in csv.DictReader(open(os.path.join(HERE, "bound_check.tsv")), delimiter="\t"):
        f = set(r["flags"].split(";"))
        if f & {"end", "outjmp", "overlap", "midcall"}: flagged.append(int(r["va"], 16))
    # direct call targets: from the index functions' own decode (same as bound_check)
    calls_into = set()
    for va in starts:
        e = ix[va]
        if e["grouping"] == "eh" or va >= CRT_START: continue
        o = va - T0
        for i in md.disasm(TB[o:o + e["size"]], va):
            if i.mnemonic == "call" and i.op_str.startswith("0x"): calls_into.add(int(i.op_str, 16))
    REAL.update(b for b in entry_rows if real_entry(b, calls_into))
    plan = {}; notes = []
    FILL = (b"\x8b\xff", b"\x8d\x49\x00", b"\x8d\x64\x24\x00", b"\x90")
    for va in flagged:
        if va in plan and plan[va].get("grouping") == "fragment": continue
        raw = TB[va - T0: va - T0 + ix[va]["size"]]
        if ix[va]["size"] <= 4 and (set(raw) <= {0x90, 0xCC} or (raw in FILL and va not in REAL)):
            plan[va] = dict(grouping="filler"); notes.append("%X: %d B of alignment filler -> filler" % (va, len(raw))); continue
        if va % 16 and TB[va - T0 - 1] not in (0xCC, 0x90):
            k = bisect.bisect_left(starts, va) - 1
            pend = starts[k] + ix[starts[k]]["size"] if k >= 0 else T0
            c = (va & ~15); moved = False
            while c >= pend:
                if is_fn_start(c) or c == ((pend + 15) & ~15):
                    sc = trace(c)
                    if covers(va, sc):
                        e2 = max(a + z for a, z in sc.items())
                        plan[va] = dict(address=c, size=e2 - c)
                        notes.append("%X: starts mid-function; real start %X, size %d -> %d" % (va, c, ix[va]["size"], e2 - c))
                        moved = True; break
                c -= 16
            if moved: continue
        seen = trace(va)
        for _ in range(8):                                  # rows starting mid-instruction are not entries
            bogus = [b for b in starts if b != va and b in REAL and mid_insn(b, seen)]
            if not bogus: break
            for b in bogus: REAL.discard(b); notes.append("%X: row %X starts inside one of its instructions" % (va, b))
            seen = trace(va)
        end = max(a + s for a, s in seen.items())
        inner = [b for b in starts if va < b < end and ix[b]["grouping"] not in ("eh", "fragment")]
        stop = end
        for b in inner:
            if b in REAL:
                stop = min(stop, b) if not any(a < b for a in seen if a > va and a + seen[a] > b) else stop
                notes.append("%X: shares code with real entry %X (kept separate)" % (va, b))
            else:
                plan[b] = dict(grouping="fragment"); notes.append("%X: row %X is a piece of it -> fragment" % (va, b))
        # midcall entries inside the traced body that this function's own flow does not need
        for c in sorted(x for x in calls_into if va < x < stop and x not in ix):
            notes.append("%X: called at +%X (second entry; left inside, see note)" % (va, c - va))
        cur = ix[va]["size"]
        if stop - va != cur:
            plan.setdefault(va, {})["size"] = stop - va
            notes.append("%X: size %d -> %d" % (va, cur, stop - va))
    for n in notes: print(n)
    print("%d rows to change" % len(plan))
    if apply and plan:
        p = fnindex.INDEX; L = open(p).read().split("\n"); hdr = L[0].split("\t"); k = {h: i for i, h in enumerate(hdr)}
        open(p + ".bak", "w").write("\n".join(L))
        out = []
        for l in L:
            c = l.split("\t")
            if len(c) >= len(hdr) and re.fullmatch(r"[0-9A-F]{8}", c[0]) and int(c[0], 16) in plan:
                ch = plan[int(c[0], 16)]
                if "address" in ch: c[0] = "%08X" % ch["address"]
                if "size" in ch:
                    c[k["size"]] = str(ch["size"]); c[k["end"]] = "%08X" % (int(c[0], 16) + ch["size"] - 1)
                if "grouping" in ch: c[k["grouping"]] = ch["grouping"]
            out.append("\t".join(c))
        open(p, "w").write("\n".join(out)); print("written", p)

if __name__ == "__main__":
    main()
