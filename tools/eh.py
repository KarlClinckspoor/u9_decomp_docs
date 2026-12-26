#!/usr/bin/env python3
"""EH structural matcher for VC5 /GX functions (R3).

Works on two LINKED images (original u9.exe and the candidate exe), the same way on
both sides, so no COFF parsing is needed:

  prologue   push <handler thunk>           (after `push -1`)
  thunk      mov eax,<FuncInfo> ; jmp <__CxxFrameHandler>
  FuncInfo   magic 0x19930520, maxState, pUnwindMap, nTryBlocks, pTryBlockMap
  unwind     maxState x {toState, action}             action = cleanup funclet or 0
  try block  nTryBlocks x {tryLow, tryHigh, catchHigh, nCatches, pHandlerArray}
  handler    nCatches x {adjectives, pType, dispCatchObj, addressOfHandler}
  type       TypeDescriptor {pVFTable, spare, char name[]}   (".?AV...")

Pointers are FOLLOWED, never compared by value. Everything else must be equal:
counts, states, adjectives, catch-object displacements, type names, and the code of
every cleanup funclet / catch handler (instruction by instruction, with call/jmp
targets and address operands accepted only when both sides refer to the same
original address: manifest symbol, the function itself (+offset), or the funclet's
counterpart).

API (used by mcheck.compare_func):
  frame_of(img, va)            -> EHFrame or None   (prologue -> thunk -> FuncInfo)
  compare(orig, cand, fo, fn, same_ref) -> (ok, detail)
      same_ref(ao, an) -> bool : the caller's manifest resolver (mcheck)

CLI:
  eh.py dump 0x4F9850          print the original's EH tables for a function
  eh.py survey                 parse every FuncInfo reachable from the export; report
                               counts and any table the parser cannot read
"""
import os, re, struct, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'tools'))

MAGIC = 0x19930520
MAX_STATES = 4096        # sanity bounds for a table read from an unknown image
MAX_TRY = 256
MAX_CATCH = 64


class Image:
    """A PE image read through objdump section headers (mcheck's model)."""
    def __init__(self, exe):
        import mcheck
        self.exe = exe
        self.secs = mcheck.sections(exe)
        with open(exe, "rb") as f:
            self.data = f.read()
        self._dis = {}

    def off(self, va):
        for name, size, vma, off in self.secs:
            if vma <= va < vma + size:
                return off + (va - vma)
        return None

    def u32(self, va):
        o = self.off(va)
        if o is None or o + 4 > len(self.data):
            return None
        return struct.unpack_from("<I", self.data, o)[0]

    def i32(self, va):
        v = self.u32(va)
        return None if v is None else struct.unpack("<i", struct.pack("<I", v))[0]

    def cstr(self, va, limit=512):
        o = self.off(va)
        if o is None:
            return None
        e = self.data.find(b"\0", o, o + limit)
        return None if e < 0 else self.data[o:e].decode("latin-1")

    def disasm(self, start, n=0x200):
        import mcheck
        key = (start, n)
        if key not in self._dis:
            self._dis[key] = mcheck.disasm(self.exe, start, start + n)
        return self._dis[key]


class EHFrame:
    def __init__(self, func, push_at, thunk, funcinfo, handler):
        self.func, self.push_at, self.thunk = func, push_at, thunk
        self.funcinfo, self.handler = funcinfo, handler

    def __repr__(self):
        return (f"EHFrame(func={self.func:#x}, push@{self.push_at:#x}, thunk={self.thunk:#x}, "
                f"funcinfo={self.funcinfo:#x}, handler={self.handler:#x})")


def frame_of(img, va):
    """Find the /GX prologue: `push -1; push <thunk>` (6A FF 68 imm32) in the first 24
    bytes, with or without an ebp frame before it, then follow the thunk
    (B8 <FuncInfo>; E9 rel32) and check the FuncInfo magic. None if not an EH function."""
    o = img.off(va)
    if o is None:
        return None
    i = img.data.find(b"\x6a\xff\x68", o, o + 24)
    k = 2
    if i < 0:      # frame over 4 KB (calls _chkstk): push -1; mov eax,fs:[0]; push <thunk> (61BED0, 505700; 2026-12-23)
        i = img.data.find(b"\x6a\xff\x64\xa1\0\0\0\0\x68", o, o + 24)
        k = 8
    if i < 0:
        return None
    push_at = va + (i - o) + k
    thunk = struct.unpack_from("<I", img.data, i + k + 1)[0]
    t = img.off(thunk)
    if t is None or img.data[t] != 0xB8 or img.data[t + 5] != 0xE9:
        return None
    fi = struct.unpack_from("<I", img.data, t + 1)[0]
    handler = (thunk + 10 + struct.unpack_from("<i", img.data, t + 6)[0]) & 0xFFFFFFFF
    if img.u32(fi) != MAGIC:
        return None
    return EHFrame(va, push_at, thunk, fi, handler)


def read_funcinfo(img, fi):
    """Parse a FuncInfo and everything it points to. Raises ValueError if unreadable."""
    def need(v, what):
        if v is None:
            raise ValueError(f"{what}: unreadable")
        return v
    if img.u32(fi) != MAGIC:
        raise ValueError(f"funcinfo {fi:#x}: bad magic")
    max_state = need(img.u32(fi + 4), "maxState")
    p_unwind = need(img.u32(fi + 8), "pUnwindMap")
    n_try = need(img.u32(fi + 12), "nTryBlocks")
    p_try = need(img.u32(fi + 16), "pTryBlockMap")
    if max_state > MAX_STATES or n_try > MAX_TRY:
        raise ValueError(f"funcinfo {fi:#x}: maxState {max_state} nTry {n_try} out of range")
    if (max_state == 0) != (p_unwind == 0) or (n_try == 0) != (p_try == 0):
        raise ValueError(f"funcinfo {fi:#x}: count/pointer disagree")
    unwind = []
    for i in range(max_state):
        to = need(img.i32(p_unwind + 8 * i), "toState")
        act = need(img.u32(p_unwind + 8 * i + 4), "action")
        unwind.append((to, act))
    tries = []
    for i in range(n_try):
        base = p_try + 20 * i
        lo, hi, chi, ncat, phand = (need(img.i32(base + 4 * j), "tryblock") for j in range(5))
        if not 0 <= ncat <= MAX_CATCH:
            raise ValueError(f"tryblock {i}: nCatches {ncat}")
        cats = []
        for c in range(ncat):
            hb = (phand & 0xFFFFFFFF) + 16 * c
            adj = need(img.u32(hb), "adjectives")
            ptype = need(img.u32(hb + 4), "pType")
            disp = need(img.i32(hb + 8), "dispCatchObj")
            addr = need(img.u32(hb + 12), "addressOfHandler")
            tname = None if ptype == 0 else need(img.cstr(ptype + 8), "type name")
            cats.append(dict(adj=adj, type=tname, disp=disp, handler=addr))
        tries.append(dict(lo=lo, hi=hi, catchhigh=chi, catches=cats))
    return dict(max_state=max_state, unwind=unwind, tries=tries)


def funclet_ins(img, start, limit=0x400):
    """Instructions of a funclet/catch block: up to the ret/jmp that is not followed
    by a pending internal branch target."""
    import mcheck
    s = mcheck.sweep_from(img.exe, start, limit)
    if s:                              # from the disassembly in memory, when the block ends inside it
        out, ended = _funclet_end(s)
        if ended:
            return out
    return _funclet_end(img.disasm(start, limit))[0]


def _funclet_end(ins):
    out, pending = [], set()
    for a, b, t in ins:
        out.append((a, b, t))
        m = re.match(r"j\w+\s+0x([0-9a-f]+)", t)
        if m and not t.startswith("jmp"):
            tgt = int(m.group(1), 16)
            if tgt > a:
                pending.add(tgt)
        pending = {p for p in pending if p > a}
        if (t.startswith("ret") or t.startswith("jmp")) and not pending:
            return out, True
    return out, False


def compare_code(io, inn, same_ref, what):
    """Instruction-by-instruction compare; differing 32-bit operands are accepted when
    same_ref(orig_value, cand_value) holds (rel32 targets decoded from the text)."""
    if len(io) != len(inn):
        return False, f"{what}: {len(io)} vs {len(inn)} instructions"
    for (oa, ob, ot), (na, nb, nt) in zip(io, inn):
        if ob == nb:
            continue
        if len(ob) != len(nb):
            return False, f"{what} @{oa:#x}: {ot!r} vs {nt!r}"
        bo = re.match(r"(call|jmp|j\w+)\s+0x([0-9a-f]+)", ot)
        bn = re.match(r"(call|jmp|j\w+)\s+0x([0-9a-f]+)", nt)
        if bo and bn and ob[0] == nb[0] and len(ob) == 5:
            if same_ref(int(bo.group(2), 16), int(bn.group(2), 16)):
                continue
            return False, f"{what} @{oa:#x}: {ot!r} vs {nt!r} (target)"
        # one differing imm32/disp32: find the 4-byte window that differs
        diffs = [i for i in range(len(ob)) if ob[i] != nb[i]]
        lo = diffs[0]
        ok = False
        for s in range(max(0, diffs[-1] - 3), min(lo, len(ob) - 4) + 1):
            if s <= lo and diffs[-1] < s + 4:
                vo = struct.unpack_from("<I", ob, s)[0]
                vn = struct.unpack_from("<I", nb, s)[0]
                if ob[:s] + ob[s + 4:] == nb[:s] + nb[s + 4:] and same_ref(vo, vn):
                    ok = True
                    break
        if not ok:
            return False, f"{what} @{oa:#x}: {ot!r} vs {nt!r}"
    return True, ""


def compare(orig, cand, fo, fn, same_ref):
    """Compare the EH structure of two functions (orig image/frame, cand image/frame).
    same_ref(ao, an): True when two addresses mean the same original thing."""
    try:
        to = read_funcinfo(orig, fo.funcinfo)
    except ValueError as e:
        return False, f"orig {e}"
    try:
        tn = read_funcinfo(cand, fn.funcinfo)
    except ValueError as e:
        return False, f"cand {e}"
    if not same_ref(fo.handler, fn.handler):
        return False, f"frame handler {fo.handler:#x} vs {fn.handler:#x} (needs a stub row)"
    if to["max_state"] != tn["max_state"]:
        return False, f"maxState {to['max_state']} vs {tn['max_state']}"
    if len(to["tries"]) != len(tn["tries"]):
        return False, f"nTryBlocks {len(to['tries'])} vs {len(tn['tries'])}"

    # funclets pair up by table position; inside them, a reference to the function
    # body or to a paired funclet counts as the same target
    pairs = {}

    def ref(ao, an):
        if fo.func <= ao < fo.func + 0x10000 and fn.func <= an < fn.func + 0x10000 \
                and ao - fo.func == an - fn.func:
            return True
        if pairs.get(ao) == an:
            return True
        return same_ref(ao, an)

    for i, ((so, ao), (sn, an)) in enumerate(zip(to["unwind"], tn["unwind"])):
        if so != sn:
            return False, f"unwind[{i}].toState {so} vs {sn}"
        if (ao == 0) != (an == 0):
            return False, f"unwind[{i}].action {ao:#x} vs {an:#x}"
        if ao:
            pairs[ao] = an
    for i, (bo, bn) in enumerate(zip(to["tries"], tn["tries"])):
        for k in ("lo", "hi", "catchhigh"):
            if bo[k] != bn[k]:
                return False, f"try[{i}].{k} {bo[k]} vs {bn[k]}"
        if len(bo["catches"]) != len(bn["catches"]):
            return False, f"try[{i}].nCatches {len(bo['catches'])} vs {len(bn['catches'])}"
        for c, (co, cn) in enumerate(zip(bo["catches"], bn["catches"])):
            for k in ("adj", "type", "disp"):
                if co[k] != cn[k]:
                    return False, f"try[{i}].catch[{c}].{k} {co[k]!r} vs {cn[k]!r}"
            pairs[co["handler"]] = cn["handler"]

    done = set()
    for i, (so, ao) in enumerate(to["unwind"]):
        an = tn["unwind"][i][1]
        if ao and ao not in done:
            done.add(ao)
            ok, d = compare_code(funclet_ins(orig, ao), funclet_ins(cand, an), ref,
                                 f"unwind[{i}] funclet")
            if not ok:
                return False, d
    for i, (bo, bn) in enumerate(zip(to["tries"], tn["tries"])):
        for c, (co, cn) in enumerate(zip(bo["catches"], bn["catches"])):
            if co["handler"] in done:
                continue
            done.add(co["handler"])
            ok, d = compare_code(funclet_ins(orig, co["handler"]),
                                 funclet_ins(cand, cn["handler"]), ref, f"try[{i}].catch[{c}]")
            if not ok:
                return False, d
    nf = len(done)
    return True, (f"EH ok: maxState {to['max_state']}, {len(to['tries'])} try block(s), "
                  f"{nf} funclet(s) compared")


# ---------------------------------------------------------------- CLI

def _orig():
    import mcheck
    return Image(mcheck.ORIG)


def cmd_dump(va):
    img = _orig()
    fr = frame_of(img, va)
    if not fr:
        print(f"{va:#x}: no /GX frame")
        return 1
    print(fr)
    t = read_funcinfo(img, fr.funcinfo)
    print(f"maxState {t['max_state']}  nTryBlocks {len(t['tries'])}")
    for i, (s, a) in enumerate(t["unwind"]):
        print(f"  unwind[{i}] toState {s:3d}  action {a:#x}")
        if a:
            for x, b, txt in funclet_ins(img, a):
                print(f"      {x:#x}  {b.hex():<14} {txt}")
    for i, b in enumerate(t["tries"]):
        print(f"  try[{i}] states {b['lo']}..{b['hi']} catchHigh {b['catchhigh']}")
        for c in b["catches"]:
            print(f"     catch adj {c['adj']:#x} type {c['type']} disp {c['disp']:#x} "
                  f"handler {c['handler']:#x}")
    return 0


def cmd_survey():
    import json
    img = _orig()
    import tumap
    vas = [f["va"] for f in tumap.load_funcs()]
    nfr = bad = 0
    states, ntry = {}, {}
    seen = set()
    for va in vas:
        if va is None:
            continue
        fr = frame_of(img, va)
        if not fr:
            continue
        nfr += 1
        if fr.funcinfo in seen:
            continue
        seen.add(fr.funcinfo)
        try:
            t = read_funcinfo(img, fr.funcinfo)
        except ValueError as e:
            bad += 1
            print(f"UNREADABLE {va:#x}: {e}")
            continue
        k = min(t["max_state"], 10)
        states[k] = states.get(k, 0) + 1
        ntry[len(t["tries"])] = ntry.get(len(t["tries"]), 0) + 1
    print(f"filter: {len(vas)} tumap.load_funcs() functions whose first 24 bytes hold "
          f"push -1; push <thunk>, thunk = mov eax,<FuncInfo>; jmp, FuncInfo magic ok")
    print(f"{nfr} EH frames, {len(seen)} distinct FuncInfos, {bad} unreadable")
    print("maxState histogram (10 = 10+):", dict(sorted(states.items())))
    print("nTryBlocks histogram:", dict(sorted(ntry.items())))
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "dump":
        sys.exit(cmd_dump(int(sys.argv[2], 16)))
    if len(sys.argv) >= 2 and sys.argv[1] == "survey":
        sys.exit(cmd_survey())
    print(__doc__)
    sys.exit(2)
