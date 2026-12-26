#!/usr/bin/env python3
"""predict.py FILE.cpp [--func NAME] [--range A-B] [--pad 'typedef int Tp#;'] [--at N] [--keep DIR] [-v]

Predicts, from 2 traced compiles, how the code of FILE.cpp changes when K pad declarations are inserted
before line N (default 3, like try.py --pad / the sweep scripts), for K in A..B (default 0-600).

Mechanism (C2.EXE 11.00.7303): before CSE and again later, C2 gives every operand node a key
  key = rank<<16 | hash16          (0x405301 = rank, 0x4053bf = hash16, keyed by 0x40516b / 0x4071fe)
and orders operands by key, DESCENDING, with the comparator 0x408d58: n-ary commutative lists (address sums,
add/imul/or chains) are sorted with it (0x40922a), binary operands are swapped with it (0x465eed).
hash16 of a symbol leaf is its IL symbol number (C1 numbers every file-scope symbol: typedef 1, empty struct 7,
...); a memory load is disp ^ opcode ^ hash(address); an n-ary node is opcode ^ XOR(children hash);
a CSE temp copies the key of its defining expression; constants hash their value.
So every comparison is between XOR-combinations of symbol numbers: inserting K symbols before the function
adds K to every user symbol number, and the order flips when the XORs cross over.  Equal rank is the common
case, and then only hash16 decides.

The script runs the real C2 twice under mytr.exe (pads K=A and K=A+1) to learn every compared key as a
formula  const ^ XOR(sym_i + d_i*K), then evaluates all comparisons for every K and groups the K values
by the vector of comparison outcomes ("signature"). Same signature => same code (prediction).
Output: the K ranges of each signature, which comparisons differ from K=A, and (with --func) only the
comparisons made while compiling that function.
"""
import sys, os, re, subprocess, argparse, collections
W = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(W, '..', '..', 'match')); import vc5   # u9: flags as every other tool
SRCNAME = ['']
BP = ("4053bf:H,40540e:h,40542a:h,40545e:h,4054a7:h,4054b4:h,4054d1:h,4054fb:h,405507:h,465ee7:h,"
      "405301:K,405344:k,4053af:k,408d58:C,4418bb:B,4419e7:B,414a64:F")
LEAFT = {1, 2, 3, 4, 8}          # hash = a symbol-like number
MEMT = {5, 6}                    # hash = disp ^ op ^ hash(child)
NARY = set(range(11, 21))        # hash = op ^ xor(children hash)

def padded(src, k, pad, at):
    L = src.split('\n'); L[at - 1:at - 1] = [pad.replace('#', str(i)) for i in range(k)]; return '\n'.join(L)

INC = []                                           # u9: include dirs (the source file's folder, its RUN's include/)
def zp(path): return 'Z:' + os.path.abspath(path).replace('/', '\\')

def trace(src, tag, keep):
    d = os.path.join(keep, tag); os.makedirs(d, exist_ok=True)
    key = os.path.basename(keep.rstrip('/')).split('-')[0]
    f = os.path.join(d, 'P_%s.cpp' % tag); open(f, 'w').write(src)
    # review Dec 15 T3: vc5.flags_for's rule (base + per-file + the marker in lines 1-5, cut at a triple space);
    # a file marked /Oa alone was traced without /O2 /GX
    mk = next((l for l in src.split('\n')[:5] if l.startswith('// vc5flags:')), '')
    fl = vc5.BASE_FLAGS + getattr(vc5, 'PER_FILE_FLAGS', {}).get(SRCNAME[0], []) + (re.findall(r'(?<!\S)/\S+', mk.split(':', 1)[1].split('   ')[0]) if mk else [])
    fl = fl + ['/I' + zp(i) for i in INC + [os.path.join(W, '..', '..', 'toolchain', 'msvc5-sp3', 'INCLUDE')]]          # u9: the copy is compiled elsewhere; find the original's headers; last: <stdlib.h> (2026-12-22)
    r = subprocess.run(['bash', W + '/tc.sh', f, d, BP] + fl, capture_output=True, text=True)
    lg = os.path.join(d, 'dbg.log')
    if r.returncode or not os.path.exists(lg):    # T9: never read a log or obj left by an earlier compile
        raise RuntimeError('compile failed (%s): %s' % (tag, (r.stdout + r.stderr)[-400:]))
    return open(lg).read().split('\n'), f[:-4] + '.obj'

class Form:
    """hash16 as  c ^ XOR(leaves);  leaves = frozenset of K-run leaf values (odd parity)."""
    __slots__ = ('c', 'l')
    def __init__(s, c=0, l=frozenset()): s.c = c & 0xffff; s.l = l
    def x(s, o): return Form(s.c ^ o.c, s.l ^ o.l)
    def ev(s, val):
        h = s.c
        for v in s.l: h ^= val(v)
        return h & 0xffff
    def __repr__(s): return '%x^%s' % (s.c, '^'.join('s%x' % v for v in sorted(s.l))) if s.l else '%x' % s.c

def parse(lines):
    """returns events: list of ('C', fa, fb, ka, kb, ret) / ('B', form) / ('F',) and leaf list in order."""
    stack = []; byptr = {}; byval = {}; ev = []; leaves = []
    def lookup(p, v):
        if v == 0: return (0, Form(0))
        if p in byptr and byptr[p][0] == v: return byptr[p][1:]
        if v in byval: return byval[v]
        return (v >> 16, Form(v & 0xffff))            # unknown: constant
    e3 = []
    for ln in lines:
        t = ln.split()
        if not t: continue
        if t[0] == 'E4':
            n, ty, op, ch = int(t[1], 16), int(t[2]), int(t[3], 16), int(t[4], 16)
            kids = [tuple(int(y, 16) for y in x.split(':')) for x in t[6:]]
            stack.append([n, ty, op, kids, []])
        elif t[0] == 'R4':
            v = int(t[1], 16) & 0xffff; n, ty, op, kids, sub = stack.pop()
            if ty in NARY:
                f = Form(op)
                for p, kv in kids: f = f.x(lookup(p, kv)[1])
            elif ty in MEMT and sub:
                f = Form(v ^ sub[-1][0]).x(sub[-1][1])
            elif ty in LEAFT and sub:
                f = sub[-1][1]
            elif ty in LEAFT:
                f = Form(0, frozenset([v])); leaves.append(v)
            else:
                f = Form(v)
            if f.ev(lambda q: q) != v: f = Form(v)      # safety: formula must reproduce the value
            if stack: stack[-1][4].append((v, f))
            byptr.setdefault(('h', n), None); byptr[('h', n)] = (v, f)
        elif t[0] == 'E3':
            e3.append(int(t[1], 16))
        elif t[0] == 'R3':
            v = int(t[1], 16); n = e3.pop()
            h = byptr.get(('h', n)); f = h[1] if h and h[0] == (v & 0xffff) else Form(v & 0xffff)
            byptr[n] = (v, v >> 16, f); byval[v] = (v >> 16, f)
        elif t[0] == 'C':
            a, b, ka, kb = (int(x, 16) for x in t[1:5])
            ra, fa = lookup(a, ka); rb, fb = lookup(b, kb)
            ev.append(('C', ra, fa, rb, fb, t[5], ka, kb))
        elif t[0] == 'B':
            p, k = int(t[2], 16), int(t[3], 16); r, f = lookup(p, k); ev.append(('B', f, k))
        elif t[0] == 'F':
            ev.append(('F',))
    return ev, leaves

def cmpv(x, y): return 1 if x < y else (0 if x == y else -1)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('file'); ap.add_argument('--func'); ap.add_argument('--range', default='0-600')
    ap.add_argument('--pad', default='typedef int Tp#;'); ap.add_argument('--at', type=int, default=3)
    ap.add_argument('--keep'); ap.add_argument('--inc', action='append', help='extra include dir (u9)'); ap.add_argument('--buckets', action='store_true', help='also split classes by the 16-bucket hash of keys (0x4418bb); off by default: no effect seen'); ap.add_argument('-v', action='store_true'); ap.add_argument('--check', type=int, default=0,
        help='also compile the class edges plus N random K values with --mk and report the hit rate')
    ap.add_argument('--mk', default=None, help='compile+compare script: mk.sh FILE.cpp prints IDENTICAL or N of M ...')
    a = ap.parse_args()
    A, B = map(int, a.range.split('-')); src = open(a.file).read(); SRCNAME[0] = os.path.basename(a.file)
    sd = os.path.dirname(os.path.abspath(a.file))
    INC[:] = [sd] + [x for x in (os.path.join(sd, '..', 'include'), os.path.join(sd, 'include')) if os.path.isdir(x)] + (a.inc or [])
    keep = a.keep or os.path.join(sd, 'pred', os.path.basename(a.file)[:-4])   # u9: next to the file, not in the tool folder
    l0, obj = trace(padded(src, A, a.pad, a.at), 'k%d' % A, keep)
    l1, _ = trace(padded(src, A + 1, a.pad, a.at), 'k%d' % (A + 1), keep)
    ev0, lv0 = parse(l0); ev1, lv1 = parse(l1)
    # per-pad increment of each leaf value, from the two runs (aligned by order); threshold model as fallback
    dmap = {}
    for x, y in zip(lv0, lv1): dmap.setdefault(x, y - x)
    D = collections.Counter(d for d in dmap.values() if d > 0).most_common(1); D = D[0][0] if D else 1
    shifted = [x for x, d in dmap.items() if d == D]; T = min(shifted) if shifted else 1 << 30
    dd = lambda v: dmap[v] if dmap.get(v) in (0, D) else (D if v >= T else 0)
    # function segmentation: comparisons before the k-th 'F' belong to function k (order of the obj's symbol table)
    fnames = []
    try:
        sys.argv = ['compare', obj]; import importlib.util
        d = open(obj, 'rb').read()
        import struct
        n, _, so, ns, oh = struct.unpack_from('<HIIIH', d, 2); st = so + 18 * ns; i = 0
        while i < ns:
            raw = d[so + 18 * i:so + 18 * i + 18]; v, sec, ty, cl, aux = struct.unpack_from('<IhHBB', raw, 8)
            if ty == 0x20 and sec > 0 and cl in (2, 3):   # review T8: statics and _$E (class 3) have an F event too
                o = struct.unpack_from('<I', raw, 4)[0]
                nm = raw[:8].rstrip(b'\0') if raw[:4] != b'\0' * 4 else d[st + o:d.index(b'\0', st + o)]
                fnames.append(nm.decode())
            i += 1 + aux
    except Exception: pass
    seg = 0; evs = []
    for e in ev0:
        if e[0] == 'F': seg += 1; continue
        evs.append((seg, e))
    nseg = seg
    def fsel(s):
        if not a.func: return True
        if s < len(fnames): return a.func.lower() in fnames[s].lower()
        return False
    use = [e for s, e in evs if fsel(s)]
    if a.func and not use:
        print('no comparisons attributed to %s; functions in order: %s' % (a.func, fnames)); use = [e for s, e in evs]
    def sig(K):
        val = lambda v: v + dd(v) * (K - A)
        out = []
        for e in use:
            if e[0] == 'C':
                _, ra, fa, rb, fb, ret, ka, kb = e
                out.append(cmpv((ra << 16) | fa.ev(val), (rb << 16) | fb.ev(val)))
            elif a.buckets:
                h = e[1].ev(val); out.append((h & 15) ^ ((h >> 8) & 15))
            else: out.append(None)
        return tuple(out)
    s0 = sig(A); groups = collections.OrderedDict(); runs = []
    for K in range(A, B + 1):
        s = sig(K)
        if s not in groups: groups[s] = len(groups)
        g = groups[s]
        if runs and runs[-1][0] == g and runs[-1][2] == K - 1: runs[-1][2] = K
        else: runs.append([g, K, K])
    print('file %s  pads "%s" before line %d, K=%d..%d; per-pad symbol shift %d (symbols >= %#x shift)' % (os.path.basename(a.file), a.pad, a.at, A, B, D, T))
    print('functions (C2 order): %s; comparisons used: %d of %d' % (fnames, len(use), len(evs)))
    ci = [i for i, e in enumerate(use)]
    for s, g in groups.items():
        diff = [i for i in range(len(s)) if s[i] != s0[i]]
        rng = ' '.join('%d-%d' % (x[1], x[2]) if x[1] != x[2] else '%d' % x[1] for x in runs if x[0] == g)
        print('class c%d: K = %s   (try K=%d)' % (g, rng, min(x[1] for x in runs if x[0] == g)))
        if a.v or g:
            for i in diff[:6]:
                e = use[i]
                if e[0] == 'C': print('    cmp#%d at %s: key %x (%x|%r) vs %x (%x|%r): %+d -> %+d' % (i, e[5], e[6], e[1], e[2], e[7], e[3], e[4], s0[i], s[i]))
                else: print('    bucket#%d of key %x (%r): %d -> %d' % (i, e[2], e[1], s0[i], s[i]))
    if a.v:
        for i, e in enumerate(use):
            if e[0] == 'C': print('  cmp#%d ret %s: %x|%r  vs  %x|%r' % (i, e[5], e[1], e[2], e[3], e[4]))
    if a.check:
        import random
        Ks = sorted(set([A] + [r[1] for r in runs] + [r[2] for r in runs]))
        rest = [K for K in range(A, B + 1) if K not in Ks]; random.seed(1)
        Ks = sorted(set(Ks + random.sample(rest, min(a.check, len(rest)))))
        key = os.path.basename(a.file).split('-')[0]
        mk = os.environ.get('VC5MK') or a.mk
        if not mk:
            sys.exit('--check needs a compile+compare script: pass --mk PATH/mk.sh or set VC5MK')
        res = {}; d = os.path.join(keep, 'chk'); os.makedirs(d, exist_ok=True)
        for K in Ks:
            f = os.path.join(d, '%s-c%d.cpp' % (key, K)); open(f, 'w').write(padded(src, K, a.pad, a.at))
            r = subprocess.run(['bash', mk, f], capture_output=True, text=True).stdout
            obj2 = f[:-4] + '.obj'; res[K] = (r.split('\n')[0], open(obj2, 'rb').read() if os.path.exists(obj2) else b'')
            for x in ('.obj', '.err', '.cpp'):
                try: os.remove(f[:-4] + x)
                except OSError: pass
        # prediction: same class => same compare line; check pairwise against the class representative
        gof = {K: g for g, x, y in runs for K in range(x, y + 1)}
        rep = {}; ok = bad = 0; lines = []
        for K in Ks:
            g = gof[K]
            if g not in rep: rep[g] = K; continue
            same = res[K][0] == res[rep[g]][0]
            ok += same; bad += not same
            if not same: lines.append('  MISS K=%d (class %d, rep K=%d): %s | %s' % (K, g, rep[g], res[K][0][:60], res[rep[g]][0][:60]))
        # and different classes should differ (not required, but informative)
        byres = collections.defaultdict(set)
        for K in Ks: byres[res[K][0]].add(gof[K])
        print('check: %d compiles; same-class agreement %d/%d' % (len(Ks), ok, ok + bad))
        for l in lines[:10]: print(l)
        for r, gs in byres.items(): print('  result %-50s <- classes %s' % (r[:50], sorted(gs)))
        print('  K -> result: ' + ' '.join('%d:%s' % (K, 'I' if res[K][0].startswith('IDENT') else res[K][0].split()[0]) for K in Ks))

if __name__ == '__main__': main()
