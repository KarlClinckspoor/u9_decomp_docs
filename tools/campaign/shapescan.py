"""Scan near-misses for the set 5 shapes (rules 182-187).

  uv run python model_eval/shapescan.py LOG              near misses named in a pad sweep log (worker scratch files)
  uv run python model_eval/shapescan.py --va HEX SRC..   one address against the given source file(s)

Q1 exit block copied or shared (rules 182-184): the original's epilogue is measured in bytes; C2 copies it into the
   return paths when its estimate is <= 20 (real size, -3 for a disp32 / add esp,imm32 frame, -1 more in the first
   function compiled in a file). So: estimate 21 + copies in the original = the original was first in its file;
   estimate <= 20 + one shared END = the source had one return (or a goto) where we have several, etc.
Q2 callee-saved pushes before/after the first conditional jump (rule 187): delayed pushes need a single exit
   after the test; pushes at entry with a second exit. Registers used in the entry block are always saved at entry.
Run from analysis/u9exe."""
import re, sys, os
U = os.environ.get('U9E') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, U + '/c2trace'); sys.path.insert(0, U + '/match')
import quick as Q, rowpick as R, mcheck, capstone

EPI = re.compile(r'^(pop e..|add esp, \S+|mov esp, ebp|leave|mov ecx, dword ptr \[esp[^\]]*\]|mov ecx, dword ptr \[ebp[^\]]*\]'
                 r'|mov dword ptr fs:\[0\], ecx|mov ecx, dword ptr \[ebp - 0xc\])$')


def exits(code, va):
    """[(start, size, disp32)] of each epilogue: the run of EPI instructions ending in a ret."""
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    I = list(md.disasm(code, va)); out = []
    for j, x in enumerate(I):
        if x.mnemonic != 'ret': continue
        i = j
        while i > 0 and EPI.match((I[i - 1].mnemonic + ' ' + I[i - 1].op_str).strip()): i -= 1
        blk = I[i:j + 1]
        d32 = any(re.search(r'\[e[sb]p [+-] 0x([0-9a-f]+)\]', b.op_str) and int(re.search(r'0x([0-9a-f]+)\]', b.op_str)[1], 16) > 0x7f
                  for b in blk) or any(b.mnemonic == 'add' and b.op_str.startswith('esp') and b.size >= 6 for b in blk)
        out.append((blk[0].address, sum(b.size for b in blk), d32))
    return out


def est(size, d32, first):
    return size - (3 if d32 else 0) - (1 if first else 0)


def shape(L):
    rest = sum(1 for x in L if re.match(r'mov .*fs:.*, e[a-d]x', x))
    cj = next((i for i, x in enumerate(L) if re.match(r'j(?!mp)', x)), len(L))
    pushes = [i for i, x in enumerate(L) if re.match(r'push e(bx|bp|si|di)$', x)]
    rets = sum(1 for x in L if x.startswith('ret'))
    return rest, sum(1 for i in pushes if i < cj), sum(1 for i in pushes if i > cj), rets


def tags_for(h, size, A, B):
    va = int(h, 16); s = mcheck.sections(mcheck.ORIG)
    ex = exits(mcheck.read_bytes(mcheck.ORIG, s, va, size), va)
    so, sb = shape(A), shape(B); T = []
    if ex:
        big = max(ex, key=lambda e: e[1]); n, d32 = big[1], big[2]
        e0, e1 = est(n, d32, False), est(n, d32, True)
        copies = sum(1 for e in ex if e[1] == n)
        info = 'exit %dB%s est %d (first-in-file %d), orig %d cop%s' % (n, ' disp32' if d32 else '', e0, e1, copies, 'y' if copies == 1 else 'ies')
        if copies > 1 and e0 > 20 >= e1: T.append('Q1 FIRST-IN-FILE: %s -> the original was the first function of its .cpp (rule 184)' % info)
        elif copies > 1 and e0 > 20: T.append('Q1 ?: %s, but estimate > 20 even first: check the exit size count' % info)
        elif copies == 1 and so[3] == 1 and sb[3] > 1 and e0 <= 20: T.append('Q1 ONE-EXIT: %s, ours %d rets -> the source has one return/goto end (rules 182-183)' % (info, sb[3]))
        elif copies == 1 and sb[3] > so[3] and e0 > 20 >= e1: T.append('Q1 NOT-FIRST: %s, ours copies it -> ours is compiled first in its file; put a non-inline function in front (rule 184)' % info)
        elif so[3] != sb[3]: T.append('Q1 rets orig %d ours %d (%s)' % (so[3], sb[3], info))
    if so[0] == 1 and sb[0] > 1: T.append('Q1 shared-END (orig 1 fs:[0] restore, ours %d)' % sb[0])
    if so[0] > 1 and sb[0] == 1: T.append('Q1 reverse (orig %d restores, ours 1: first in file?)' % so[0])
    if (so[1], so[2]) != (sb[1], sb[2]) and so[1] + so[2] == sb[1] + sb[2]:
        why = ('orig delays the saves: the source has ONE exit after the test (rule 187)' if so[2] > sb[2]
               else 'orig saves at entry: the source has a second exit/early-out, or uses the register in the entry block (rule 187)')
        T.append('Q2 pushes before/after first jcc: orig %d/%d, ours %d/%d: %s' % (so[1], so[2], sb[1], sb[2], why))
    return T


def check(h, src, label=''):
    size = Q.size_of(h); ob = os.path.join(U, 'c2trace', 'w', 'scan_%d.obj' % os.getpid())
    i = max(src.rfind('/scratch/'), src.rfind('/src/')); Q.CWD = src[:i] if i > 0 else os.path.dirname(src)   # /Iinclude is relative
    r = Q.comp(src, ob, R.flags(src))
    if r.returncode: print(label, h, 'NOCOMPILE', src); return
    del Q.NOTE[:]
    b = Q.best(h, size, ob, src)
    if os.path.exists(ob): os.remove(ob)
    if not b: print(label, h, 'NOFUNC', src); return
    n, k, c, A, B, mm = b
    T = tags_for(h, size, A, B)
    if not T and os.environ.get('V'):
        va = int(h, 16); ex = exits(mcheck.read_bytes(mcheck.ORIG, mcheck.sections(mcheck.ORIG), va, size), va)
        T = ['(V) exits %s, shape orig %s ours %s' % (ex and [(hex(a), n_, d) for a, n_, d in ex], shape(A), shape(B))]
    print(f'{label} {h} ({n} differ, {os.path.basename(src)}): ' + ('; '.join(T) if T else 'no Q1/Q2 shape'), flush=True)


if __name__ == '__main__':
    if sys.argv[1] == '--va':
        h = sys.argv[2].upper().lstrip('0')
        for f in sys.argv[3:]: check(h, os.path.abspath(f))
        sys.exit()
    seen = set()
    for l in open(sys.argv[1]):
        m = re.match(r'(\S+) (\S+): (?:before \d+ \(|best \d+ in )([^ )]+)', l)
        if not m: continue
        rid, h, f = m.groups()
        if (rid, h) in seen: continue
        seen.add((rid, h)); run = f'{U}/match_eval_{rid}_sonnet'; src = os.path.join(run, 'scratch', f)
        if not os.path.exists(src): continue
        os.chdir(run); check(h, src, rid)
