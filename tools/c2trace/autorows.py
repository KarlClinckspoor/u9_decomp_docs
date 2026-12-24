"""autorows.py HEX FILE.cpp [--size N] [--fun NAME] [--rows R.tsv [--append]] (EH funclet destructor rows included): rows for the symbols a function references, read from the original.

Use when the instructions already match (quick.py: 0 differences) but try.py fails on call targets or data addresses: every relocation
in our function then sits at the same offset as the original's operand, so the original's bytes there give the symbol's address.
rel32 (calls/jumps) -> target = va + off + 4 + rel; dir32 -> the absolute value (minus the reloc addend if any).
Prints manifest rows (stub for functions, bss for data) for symbols that have no row in the run's manifest.tsv or the given --rows file.
Run it from a worker folder (match_eval_*), like quick.py."""
import rowpick as R
import re, os, struct, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quick as Q
import mcheck

def coff(path):
    d = open(path, 'rb').read()
    n, _, so, ns, oh = struct.unpack_from('<HIIIH', d, 2); st = so + 18 * ns
    S = [struct.unpack_from('<8sIIIIIIHHI', d, 20 + oh + 40 * i) for i in range(n)]
    syms = {}; i = 0
    while i < ns:
        raw = d[so + 18 * i:so + 18 * i + 18]
        v, sec, ty, cl, aux = struct.unpack_from('<IhHBB', raw, 8)
        o = struct.unpack_from('<I', raw, 4)[0]
        nm = raw[:8].rstrip(b'\0').decode('latin-1') if raw[:4] != b'\0' * 4 else d[st + o:d.index(b'\0', st + o)].decode('latin-1')
        syms[i] = (nm, v, sec, ty); i += 1 + aux
    return d, S, syms

def decode(code):
    """offset of every byte -> (start, length, mnemonic) of its instruction"""
    import capstone
    m = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); m.skipdata = True; r = {}
    for i in m.disasm(code, 0):
        for k in range(i.address, i.address + i.size): r[k] = (i.address, i.size, i.mnemonic)
    return r
def at(m, o): return m.get(o) if m.get(o) == m.get(o + 3) else None

def known_starts():
    s = set(); f = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'config', 'functions.tsv')
    for p in (f, 'manifest.tsv'):
        if os.path.exists(p):
            for l in open(p): s |= {int(c, 16) for c in l.rstrip('\n').split('\t')[:4] if re.fullmatch(r'(0x)?00[0-9A-Fa-f]{6}', c)}
    return s

def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    hx, src = a[0].upper().lstrip('0'), a[1]
    opt = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else None
    va = int(hx, 16); size = int(opt('--size') or Q.size_of(hx))
    ob = os.path.join(os.path.dirname(os.path.abspath(src)) or '.', '_autorows_%d.obj' % os.getpid())   # T10: unique name
    r = Q.comp(src, ob, R.flags(src))                         # T10: the file's own flags (PER_FILE_FLAGS, marker)
    if r.returncode: sys.exit('compile failed:\n' + (r.stdout or '')[-600:])
    d, S, syms = coff(ob)
    funcs = [(i, s) for i, s in syms.items() if s[3] == 0x20 and s[2] > 0]
    want = opt('--fun')
    if not want:                          # the symbol a func row gives this address (A9: Flx::Load, fC90, methods)
        want = Q.rowsym(hx, src)
        if want and opt('--rows') and os.path.exists(opt('--rows')):
            for l in open(opt('--rows')):
                c = l.rstrip('\n').split('\t')
                if len(c) > 4 and c[0] == 'func' and int(c[2], 16) == va: want = c[4]
        if want and not any(s[0] == want or s[0].lstrip('_') == want.lstrip('_') for i, s in funcs): want = None
    cand = [(i, s) for i, s in funcs if want and (s[0] == want or s[0].lstrip('_') == want.lstrip('_'))]
    if not cand and want: cand = [(i, s) for i, s in funcs if want in s[0]]          # --fun may be part of the name
    if not cand and not opt('--fun'): cand = [(i, s) for i, s in funcs if hx.lower() in s[0].lower()]
    if not cand: sys.exit('no function for %s: add its func row to the .tsv, or pass --fun <part of the mangled name>; '
                          'functions in the file: %s' % (hx, ', '.join(s[0] for i, s in funcs)[:600]))
    _, (fname, fv, fsec, _) = cand[0]
    sec = S[fsec - 1]; rptr, nrel = sec[5], sec[7]
    orig = mcheck.read_bytes(mcheck.ORIG, mcheck.sections(mcheck.ORIG), va, size)
    known = set()
    for f in ['manifest.tsv'] + ([opt('--rows')] if opt('--rows') else []):
        if f and os.path.exists(f):
            for l in open(f):
                c = l.rstrip('\n').split('\t')
                if len(c) >= 5: known.add(c[4])
    nxt = sorted(s[1] for i, s in funcs if s[2] == fsec and s[1] > fv)
    end = nxt[0] if nxt else sec[3]
    out = {}; IMG = mcheck.sections(mcheck.ORIG)
    ours = bytes(d[sec[4] + fv:sec[4] + min(fv + len(orig) + 16, end)])
    A, B = decode(orig), decode(ours); shifted = 0                # 2026-12-22: a row only where both listings have the same instruction (O1h, O1i, O1k got wrong addresses from shifted code)
    starts = known_starts()
    for k in range(nrel):
        off, si, ty = struct.unpack_from('<IIH', d, rptr + 10 * k)
        if not (fv <= off < end) or off - fv + 4 > len(orig): continue
        o = off - fv; nm = syms[si][0]
        if nm == fname or nm.startswith('$') or nm.startswith('.') or nm == '__except_list': continue
        x, y = at(A, o), at(B, o)
        if not x or not y or x[:3] != y[:3]: shifted += 1; continue
        val = struct.unpack_from('<I', orig, o)[0]
        if ty == 0x14: tgt = (va + o + 4 + val) & 0xffffffff          # REL32
        elif ty == 0x06: tgt = val - struct.unpack_from('<I', d, sec[4] + off)[0]   # DIR32 minus addend
        else: continue
        if ty == 0x14 and va < tgt < va + size:                       # code not aligned with the original (57B9D0: scale -> 57BAFE)
            print(f'# skipped: a call target {tgt:08X} inside the function itself; fix the alignment first'); continue
        tgt &= 0xffffffff
        if not (any(vma <= tgt < vma + sz for _, sz, vma, _o in IMG) or 0x77F000 <= tgt < 0x1336000): continue   # .data continues in memory behind its bytes in the file: uninitialised globals got no row before 2026-12-22   # T10: not in the image (sym-4 gave 'bss -FFA60000', a shifted layout gives junk)
        if ty == 0x14 and starts and tgt not in starts: print(f'# not used: {nm} -> {tgt:08X} is not a known function start (check by hand)'); continue
        out.setdefault(nm, set()).add(tgt)
    if shifted: print(f'# {shifted} references skipped: the original has another instruction at that place; run again when the code lines up')
    # EH unwind funclets: ours `jmp ??1X` must land where the original's funclet jumps (G2/A9: ElemSlot 00401DE0, Ref 00561B50)
    try:
        import ehread as E
        eo, eb = E.ehmap(E.Exe(), va), None
        x = E.Obj(ob)
        if fname in x.fn: eb = E.ehmap(x, x.fn[fname])
        for (to1, t1), (to2, t2) in zip(eo or [], eb or []):
            if to1 == 'try' or to2 == 'try': continue
            ao = re.findall(r'-> ([0-9A-F]+)\b', str(t1)); nb = re.findall(r'-> (\?\?1\S+)', str(t2))
            for a_, n_ in zip(ao, nb):
                out.setdefault(n_, set()).add(int(a_, 16))
    except Exception as e:                      # never block the ordinary rows
        print('# (EH funclet rows skipped: %s)' % e)
    os.remove(ob)
    for nm, t in sorted(out.items()):
        if nm in known: continue
        if len(t) > 1: print('# CONFLICT', nm, ' '.join('%08X' % x for x in sorted(t))); continue
        t = t.pop(); isf = nm.startswith('?') and ('@@Q' in nm or '@@Y' in nm or '@@U' in nm or '@@I' in nm) or not nm.startswith('?') and nm[1:2] != 'g'
        kind = 'stub' if 0x401000 <= t < 0x740000 else 'bss'
        row = '%s\tauto_%08x\t%08X\t%s\t%s' % (kind, t, t, '0' if kind == 'stub' else '4', nm)
        print(row)
        if '--append' in sys.argv and opt('--rows'):      # workers kept expecting --rows to be written (P5)
            with open(opt('--rows'), 'a') as fo: fo.write(row + '\n')

if __name__ == '__main__':
    main()
