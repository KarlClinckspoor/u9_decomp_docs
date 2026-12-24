"""argcheck.py HEX scratch/FILE.cpp : do our declarations of the called functions fit what those functions really take?  (run folder; also run by quick.py)
For every called function with a row it reads the ORIGINAL callee: `ret N` (stack bytes) and whether ecx / edx are read before they are
written, and compares with our decorated name; it also compares argument widths with the names of posted (matched) code at that address.
Found this way: 657F50 (4B0500 is __fastcall with a second argument in edx), 5BBF70 (5A7E40 takes an int, we declared char)."""
import sys, os, re, functools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctrace as t, rowpick as R, capstone, mcheck
MD = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); MD.detail = True
SEC = mcheck.sections(mcheck.ORIG); X = capstone.x86
FAM = {X.X86_REG_ECX: 'c', X.X86_REG_CX: 'c', X.X86_REG_CL: 'c', X.X86_REG_CH: 'c', X.X86_REG_EDX: 'd', X.X86_REG_DX: 'd', X.X86_REG_DL: 'd', X.X86_REG_DH: 'd'}
@functools.lru_cache(None)
def facts(va, depth=0):
    """(set of 'c','d' read before written, set of ret sizes) of an original function; paths are followed, at most 1500 instructions"""
    reads, rets, seen, todo, n = set(), set(), set(), [(va, frozenset('cd'))], 0
    while todo and n < 1500:
        a, live = todo.pop()
        while n < 1500:
            if (a, live) in seen: break
            seen.add((a, live)); n += 1
            try: i = next(MD.disasm(mcheck.read_bytes(mcheck.ORIG, SEC, a, 16), a), None)
            except Exception: i = None
            if i is None: return reads, rets
            m, ops = i.mnemonic, i.operands
            zero = m in ('xor', 'sub', 'sbb') and len(ops) == 2 and ops[0].type == ops[1].type == X.X86_OP_REG and ops[0].reg == ops[1].reg
            rd, wr = i.regs_access(); push_c = m == 'push' and i.op_str == 'ecx'       # `push ecx` makes room for a local
            if not zero and not push_c: reads |= {FAM[r] for r in rd if r in FAM} & live
            live = live - {FAM[r] for r in wr if r in FAM}
            tg = ops[0].imm if ops and ops[0].type == X.X86_OP_IMM else None
            if m.startswith('ret'): rets.add(tg or 0); break
            if m == 'call':
                if tg and live and depth < 2: reads |= facts(tg, depth + 1)[0] & live
                live = frozenset()
            elif m == 'jmp':
                if tg is None: break                                                    # jump table or import: this path is not followed
                a = tg; continue
            elif m[0] == 'j' and tg: todo.append((tg, live))
            a += i.size
    return reads, rets
def shape(nm):
    """(convention, argument kinds or None, struct returned) of a decorated name"""
    if nm.startswith('??1'): return ('this', [], False) if '@@' in nm else None
    m = re.match(r'\?.*?@@(.*)$', nm)
    if not m or not m[1]: return None
    s = m[1]; st = s[0] in 'YZSTKLCD'
    if not st and s[0] not in 'QAIEMU': return None                                     # data, or something unusual
    cc = s[1] if st else s[2]; r = s[2:] if st else s[3:]
    import behave as B
    return ('this' if not st and cc == 'E' else {'A': 'cdecl', 'G': 'std', 'I': 'fast'}.get(cc), B.params(nm), r[:2] == '?A' and r[2:3] in 'VUT')
def starts(va):
    try:
        import fnindex; return fnindex.size(va) is not None
    except Exception: return False
_N = {}
def names():
    if not _N:
        for l in open(R.MANIFEST, errors='replace'):
            c = l.rstrip('\n').split('\t')
            if len(c) > 4 and c[0] == 'func':
                try: _N.setdefault(int(c[2], 16), set()).add(c[4].split(' ')[0])
                except ValueError: pass
    return _N
def check(syms, src):
    """warnings for these symbols (referenced by our function)"""
    s2v = {}; out = []
    for f in R.rowfiles(src):
        for l in open(f, errors='replace'):
            c = l.rstrip('\n').split('\t')
            if len(c) > 4 and c[4].split(' ')[0] in syms and c[4].split(' ')[0] not in s2v:
                try: s2v[c[4].split(' ')[0]] = int(c[2], 16)
                except ValueError: pass
    for nm in syms:                                                                     # no row: the address in the name (f4b0500, m4c5640)
        m = re.match(r'\?[A-Za-z_]*?0*([4-7][0-9A-Fa-f]{5})(?![0-9A-Fa-f])', nm)
        if nm not in s2v and m and starts(int(m[1], 16)): s2v[nm] = int(m[1], 16)
    for nm, va in sorted(s2v.items(), key=lambda z: z[1]):
        sh = shape(nm)
        if not sh or not sh[0] or not 0x401000 <= va < 0x710000: continue
        cc, ps, st = sh; reads, rets = facts(va); w = []
        if 'd' in reads and 'c' in reads and (cc != 'fast' or ps is not None and len([p for p in ps if p < 8]) < 2): w.append('it reads edx: __fastcall with a second argument that our declaration lacks')
        if cc in ('cdecl', 'std') and 'c' in reads and 'd' not in reads: w.append('it reads ecx: a method, or __fastcall')
        if ps is not None and not st and len(rets) == 1:
            regs = 0; stack = 0
            for p in ps:
                if cc == 'fast' and p < 8 and regs < 2: regs += 1
                else: stack += 8 if p == 8 else 4
            n = next(iter(rets)); want = 0 if cc == 'cdecl' else stack
            if n != want: w.append('it removes %d bytes of arguments (ret %d), our declaration passes %d' % (n, n, want))
        for o in names().get(va, ()):
            so = shape(o)
            if so and so[1] is not None and ps is not None and o != nm and len(so[1]) == len(ps) and so[1] != ps:
                w.append('matched code declares it with other argument widths: %s (bytes %s, ours %s)' % (o, so[1], ps)); break
        if w: out.append('ARGS %08X %s: %s' % (va, nm[:60], '; '.join(w)))
    return out
def of_object(ob, fn, src):
    import subprocess
    r = subprocess.run(['objdump', '-drz', '-M', 'intel', ob], capture_output=True, text=True).stdout; on = False; S = set()
    for l in r.split('\n'):
        m = re.match(r'[0-9a-f]+ <(.*)>:', l)
        if m: on = m[1] == fn or (on and m[1].startswith('$'))
        elif on and (m := re.search(r'(?:DISP32|dir32)\s+(\?\S+)', l)): S.add(m[1])
    return check(S, src)
def main():
    import quick as Q
    hx, f = sys.argv[1].upper().lstrip('0'), sys.argv[2]; ob = t.H + '/w/ac_%d.obj' % os.getpid(); r = Q.comp(f, ob, R.flags(f))
    if r.returncode: sys.exit('COMPILE ERROR\n' + r.stdout[-800:])
    b = Q.best(hx, Q.size_of(hx), ob, f); w = of_object(ob, b[1], f) if b else []; os.remove(ob)
    print('\n'.join(w) or 'argcheck: declarations fit')
if __name__ == '__main__': main()
