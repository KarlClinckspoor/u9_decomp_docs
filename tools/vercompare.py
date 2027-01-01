#!/usr/bin/env python3
"""vercompare.py OLD NEW     pair all functions of two versions (103 105 107 118 119), by order and content; writes config/versions/OLD-NEW.tsv (hand-made corrections of the lists are lost: do not run it again for 107 118 and 118 119)
Kinds: same (addresses masked) | numbers (only offsets/constants differ: usually a class that grew) | order (same instructions,
other order) | code | new | old. Names come from the decompilation (1.19f), handed down along the chain when the TSV files of the later steps exist.
vercompare.py OLD NEW ADDR   show the differences of one function (ADDR of NEW, hex)
Run with the project's .venv (capstone). One step takes about 15 s."""
import sys, os, re, struct, difflib, collections, csv
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
T_ = os.path.dirname(os.path.abspath(__file__)); H = os.path.normpath(T_ + '/../config/versions'); U = os.path.normpath(T_ + '/../../u9_versions'); sys.path.insert(0, T_)
from pe import PE
md = Cs(CS_ARCH_X86, CS_MODE_32)
V = {'103': ('u9_v103_clean.exe', 'u9_v103.icd'), '105': ('u9_v105_clean.exe', 'u9_v105_from103.icd'), '107': ('u9_v107_clean.exe', 'u9_v107.icd'), '118': ('u9_v118_clean.exe', 'u9_v118.icd'), '119': ('u9_v119.exe', 'u9_v119.exe'), '118jp': ('u9_v118jp.exe', None)}
def functions(v):
    if not V[v][1]: return sorted((int(r['address'], 16), int(r['size'])) for r in csv.DictReader((l for l in open(f'{H}/{v}/limits.tsv') if l[0] != '#'), delimiter='\t') if r['how'] in ('same', 'split'))      # no debug table: verlimits.py
    p = f'{U}/{V[v][1]}'; d = open(p, 'rb').read(); pe = struct.unpack_from('<I', d, 60)[0]; r = struct.unpack_from('<I', d, pe+24+96+48)[0]
    x = PE(p); o = x.off(x.base + r); sz, _, q = struct.unpack_from('<III', d, o+28+16)   # second debug entry: FPO records
    return sorted({(a+0x400000, n) for a, n in (struct.unpack_from('<II', d, q+16*i) for i in range(sz//16)) if n})
def norm(e, a, n):
    o = e.off(a); L = []; end = a+n
    for i in md.disasm(e.d[o:o+n], a):
        if i.address >= end: break
        for q in re.findall(r'0x[0-9a-f]{6}', i.op_str if '[' in i.op_str else ''):
            q = int(q, 16)
            if a < q < end: end = q          # jump table: no code from there on
        s = i.mnemonic if i.mnemonic[0] == 'j' or i.mnemonic == 'call' and '[' not in i.op_str else i.mnemonic + ' ' + i.op_str
        L.append(re.sub(r'0x([4-9a-f][0-9a-f]{5}|1[0-3][0-9a-f]{5})\b', 'A', s))
    return L
def diff(x, y): return [(x[i:j], y[k:l]) for op, i, j, k, l in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes() if op != 'equal']
def kind(x, y):
    num = lambda L: [re.sub(r'\b(0x[0-9a-f]+|\d+)\b|\bA\b', '#', s) for s in L]
    if all(num(p) == num(q) for p, q in diff(x, y)): return 'numbers'
    return 'order' if collections.Counter(x) == collections.Counter(y) else 'code'
def pair(o, n):
    E, G = PE(f'{U}/{V[o][0]}'), PE(f'{U}/{V[n][0]}'); O = [(a, z, norm(E, a, z)) for a, z in functions(o)]; N = [(a, z, norm(G, a, z)) for a, z in functions(n)]; R = []
    for op, i, j, k, l in difflib.SequenceMatcher(None, [hash(tuple(t[2])) for t in O], [hash(tuple(t[2])) for t in N], autojunk=False).get_opcodes():
        if op == 'equal': R += [('same', p, q) for p, q in zip(O[i:j], N[k:l])]; continue
        A, B = O[i:j], N[k:l]; m, w = len(A), len(B); S = [[0]*(w+1) for _ in range(m+1)]; C = {}
        for x in range(m-1, -1, -1):
            for y in range(w-1, -1, -1):
                q = difflib.SequenceMatcher(None, A[x][2], B[y][2], autojunk=False); r = q.ratio() if q.quick_ratio() > .4 else 0
                C[x, y] = r; S[x][y] = max(S[x+1][y], S[x][y+1], S[x+1][y+1] + r if r > .4 else 0)
        x = y = 0
        while x < m or y < w:
            if x < m and y < w and C[x, y] > .4 and S[x][y] == S[x+1][y+1] + C[x, y]:
                R.append(('same' if A[x][2] == B[y][2] else kind(A[x][2], B[y][2]), A[x], B[y])); x += 1; y += 1
            elif x < m and (y == w or S[x][y] == S[x+1][y]): R.append(('old', A[x], None)); x += 1
            else: R.append(('new', None, B[y])); y += 1
    return R
def names(v):
    if v == '119':
        t = {}
        for l in open(T_ + '/../config/names.tsv', errors='replace'):
            c = l.rstrip('\n').split('\t')
            if re.fullmatch('[0-9A-Fa-f]{6,8}', c[0]): t[int(c[0], 16)] = (c[1] + '::' if c[1] not in ('', '-') else '') + c[2]
        return t
    n = {'103': '105', '105': '107', '107': '118', '118': '119', '118jp': '118'}[v]; p = f'{H}/{v}-{n}.tsv'
    return {int(r['old'], 16): r['name'] for r in csv.DictReader(open(p), delimiter='\t') if r['old'] and r['name']} if os.path.exists(p) else {}
if __name__ == '__main__':
    if len(sys.argv) < 3: sys.exit(__doc__)
    o, n = sys.argv[1:3]
    if len(sys.argv) > 3:
        w = int(sys.argv[3], 16); r = next(r for r in csv.DictReader(open(f'{H}/{o}-{n}.tsv'), delimiter='\t') if r['new'] and int(r['new'], 16) == w)
        if not r['old']: sys.exit('only in ' + n)
        print(r['kind'], r['name'], r['old'], '->', r['new'])
        for p, q in diff(norm(PE(f'{U}/{V[o][0]}'), int(r['old'], 16), int(r['old_size'])), norm(PE(f'{U}/{V[n][0]}'), w, int(r['new_size']))): print('  -', ' ; '.join(p)); print('  +', ' ; '.join(q))
        sys.exit()
    R = pair(o, n); T = names(n); c = collections.Counter(); b = collections.Counter()
    with open(f'{H}/{o}-{n}.tsv', 'w') as f:
        f.write('kind\told\told_size\tnew\tnew_size\tname\n')
        for k, p, q in R: c[k] += 1; b[k] += (q or p)[1]; f.write('\t'.join([k, '%06X' % p[0] if p else '', str(p[1]) if p else '', '%06X' % q[0] if q else '', str(q[1]) if q else '', T.get(q[0], '') if q else '']) + '\n')
    print(o, '->', n, ', '.join(f'{k} {c[k]} ({b[k]:,} B)' for k in ('same', 'numbers', 'order', 'code', 'new', 'old')))
