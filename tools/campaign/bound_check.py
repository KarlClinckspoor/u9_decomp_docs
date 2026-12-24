"""Check function boundaries and class tags of the REMAINING (not byte-matched) game code against our
index (index/functions.tsv), using only the original bytes.

Checks per open function F = [start, start+size):
  end      linear decode does not end exactly at start+size, or the last instruction is not a
           ret / jmp / int3 (or a call to a no-return function)  -> end is wrong
  outjmp   a jmp/jcc inside F goes outside F to an address that is NOT an index function start
           -> F is truncated, or shares a tail with a neighbour
  midcall  some call anywhere in .text targets an address strictly inside F
           -> F is really two (or more) functions
  gap      bytes between F and the next index row that are not padding (CC/90/00)
           -> code nobody owns (missed function or F ends too early)
  overlap  F overlaps the next index row
  class    index grouping says 'class' but classify_free says free/fastcall-free (or the reverse
           with vtable evidence)

Output: bound_check.tsv (va size name flags detail) and a summary.
Usage: uv run python bound_check.py [--all]   (--all: include byte-matched functions too)
"""
import os, sys, csv, json, struct, collections, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import mcheck, capstone, fnindex
from progress import ASM_RANGE, CRT_START

ALL = "--all" in sys.argv
secs = mcheck.sections(mcheck.ORIG)
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
text = [s for s in secs if s[0].startswith(".text")][0] if isinstance(secs, list) else None

ix = fnindex.load()
starts = sorted(va for va in ix if ix[va]["grouping"] not in ("fragment", "filler"))
real = [va for va in starts if ix[va]["grouping"] not in ("fragment",)]
fstart = set(va for va in starts if ix[va]["grouping"] not in ("eh", "fragment"))

# pass state per VA
res = json.load(open(os.path.join(HERE, "results.json"))); passed = set(res["pass_list"])
done = set()
for l in open(os.path.join(HERE, "manifest.tsv")):
    c = l.rstrip("\n").split("\t")
    if len(c) > 2 and c[0] == "func" and c[1] in passed:
        done.add(int(c[2], 16))

NORET = set()                       # calls that never return (ExitProcess wrappers etc.) from the export hint
for l in open(os.path.join(HERE, "..", "work", "export", "funcs.jsonl")):
    d = json.loads(l)
    if d.get("noreturn"): NORET.add(int(d["addr"], 16))

cls = {}
for r in csv.DictReader(open(os.path.join(HERE, "free_class.tsv")), delimiter="\t"):
    cls[int(r["va"], 16)] = r

# whole-.text decode once for call targets (linear per index function; good enough for direct calls)
lo_text, hi_text = min(real), CRT_START
calls_into = collections.defaultdict(list)
decoded = {}
for va in real:
    e = ix[va]
    if e["grouping"] == "eh" or va >= CRT_START: continue
    b = mcheck.read_bytes(mcheck.ORIG, secs, va, e["size"]) or b""
    il = list(md.disasm(b, va)); decoded[va] = il
    for i in il:
        if i.mnemonic == "call" and i.op_str.startswith("0x"):
            calls_into[int(i.op_str, 16)].append(i.address)

def owner(a):
    import bisect
    k = bisect.bisect_right(starts, a) - 1
    if k >= 0 and starts[k] <= a < starts[k] + ix[starts[k]]["size"]: return starts[k]
    return None


def gap_kind(va, end, nxt, g):
    """Split a non-padding gap into: switch tables of this function, missing functions, other."""
    pos = end; tables = 0; fns = []; other = 0
    while pos < nxt:
        b = g[pos - end]
        if b in (0xCC, 0x90) : pos += 1; continue
        if pos % 4 == 0 and pos + 4 <= nxt and va <= struct.unpack_from("<I", g, pos - end)[0] < end:
            pos += 4; tables += 4; continue                          # jump-table entry into this function
        if tables and pos + 1 <= nxt and b < 0x40 and not fns:       # byte index table after a jump table
            pos += 1; tables += 1; continue
        if pos % 16 == 0:                                            # aligned code: decode a candidate function
            il = []
            for i in md.disasm(g[pos - end:], pos):
                il.append(i)
                if i.mnemonic in ("ret", "jmp") or i.address + i.size >= nxt: break
            if il and il[-1].mnemonic in ("ret", "jmp"):
                stop = il[-1].address + il[-1].size
                # keep decoding past internal returns while code continues up to next padding
                fns.append((pos, stop - pos)); pos = stop; continue
        other += 1; pos += 1
    if fns and not other: return "missing-fn", "%d unindexed function(s) at %s" % (len(fns), ",".join("%X(%d B)" % f for f in fns[:3]))
    if tables and not fns and other <= 3: return "table", "switch table %d B" % tables
    if fns: return "missing-fn", "%d unindexed function(s) at %s + %d other B" % (len(fns), ",".join("%X" % f[0] for f in fns[:3]), other)
    return "gap", "%d unexplained B" % other

rows = []; counts = collections.Counter(); bytes_ = collections.Counter()
for n, va in enumerate(starts):
    e = ix[va]
    if e["grouping"] in ("eh", "fragment", "thunk", "filler") or va >= CRT_START: continue
    if not ALL and va in done: continue
    size = e["size"]; il = decoded.get(va, []); end = va + size
    flags = []; det = []
    # end
    last = il[-1] if il else None
    dec_end = last.address + last.size if last else va
    if dec_end != end:
        flags.append("end"); det.append(f"decode stops at {dec_end:X}")
    elif last.mnemonic not in ("ret", "jmp", "int3") and not (last.mnemonic == "call" and last.op_str.startswith("0x") and int(last.op_str, 16) in NORET):
        # an ending call is often a noreturn the hint does not know; report only when the next byte is real code
        nb = mcheck.read_bytes(mcheck.ORIG, secs, end, 1)
        if last.mnemonic != "call" or (nb and nb not in (b"\xcc", b"\x90")):
            flags.append("end"); det.append(f"last insn '{last.mnemonic} {last.op_str}' falls through")
    # outjmp
    outs = set()
    for i in il:
        if i.mnemonic.startswith("j") and i.op_str.startswith("0x"):
            t = int(i.op_str, 16)
            if not (va <= t < end) and t not in fstart: outs.add(t)
    if outs:
        own = sorted({owner(t) for t in outs if owner(t) is not None and owner(t) != va})
        flags.append("outjmp"); det.append(f"{len(outs)} jumps out to non-starts" + (f" inside {','.join('%X' % o for o in own[:3])}" if own else " into unowned bytes"))
    # midcall
    mids = sorted(t for t in calls_into if va < t < end)
    if mids:
        flags.append("midcall"); det.append("called at +" + ",".join("%X" % (t - va) for t in mids[:4]) + (f" ({len(mids)} entries)" if len(mids) > 4 else ""))
    # gap / overlap to next index row
    nxt = starts[n + 1] if n + 1 < len(starts) else None
    if nxt is not None and nxt < CRT_START:
        if nxt < end:
            flags.append("overlap"); det.append(f"next row {nxt:X} starts {end - nxt} B before end")
        elif nxt > end:
            g = mcheck.read_bytes(mcheck.ORIG, secs, end, nxt - end) or b""
            code = len(g) - sum(g.count(x) for x in (b"\xcc", b"\x90", b"\x00"))
            if code > 3:
                kind, info = gap_kind(va, end, nxt, g)
                flags.append(kind); det.append(f"{info} in {nxt - end} B gap before {nxt:X}")
    # class tag vs code evidence
    c = cls.get(va)
    if c:
        if e["grouping"] == "class" and c["verdict"] in ("free", "fastcall-free"):
            flags.append("class?"); det.append(f"index says class, code says {c['verdict']}")
        elif e["grouping"] != "class" and c["verdict"] == "method" and c.get("class_hint"):
            flags.append("class?"); det.append(f"index says {e['grouping']}, code says method of {c['class_hint']}")
    if va >= ASM_RANGE[0] and va < ASM_RANGE[1]: flags = [f + "(asm)" for f in flags]
    for f in flags: counts[f] += 1; bytes_[f] += size
    rows.append((va, size, e["name"], e["grouping"], ";".join(flags), " | ".join(det)))

out = os.path.join(HERE, "bound_check.tsv")
with open(out, "w") as f:
    f.write("va\tsize\tname\tgrouping\tflags\tdetail\n")
    for r in rows: f.write("%08X\t%d\t%s\t%s\t%s\t%s\n" % r)
ok = sum(1 for r in rows if not r[4])
print(f"{len(rows)} functions checked ({sum(r[1] for r in rows):,} B); clean {ok}; flagged {len(rows) - ok}")
for k, v in counts.most_common(): print(f"  {k:12s} {v:5d} functions {bytes_[k]:9,d} B")
print("wrote", out)
