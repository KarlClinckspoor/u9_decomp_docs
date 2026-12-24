"""versions.py: the versions of u9.exe we know, and which one everything is compared with.
  versions.py list                 versions, and the one in use
  versions.py make VERSION [OUT]   write that version (1.19f plus its edit list), checked by md5
  versions.py use VERSION          make it the comparison target ../u9.exe (rebuild afterwards)
  versions.py edits VERSION        its edits, readable
  versions.py diff FILE VERSION    write VERSION.edits from FILE (a new version close to 1.19f)
1.19f is the base: the program as Origin's compiler and linker wrote it. The clean copy (../u9patches/u9_119f.exe) stays outside git.
Edit list lines: file offset in 1.19f, bytes there, bytes in this version ('-' = none), what it does. Sizes may differ."""
import sys, os, hashlib
H = os.path.dirname(os.path.abspath(__file__)); U = os.path.dirname(H)
BASE = os.path.join(os.path.dirname(U), 'u9patches', 'u9_119f.exe'); TARGET = os.path.join(U, 'u9.exe')
md5 = lambda b: hashlib.md5(b).hexdigest()
rd = lambda p: open(p, 'rb').read()
def table(): return {c[0]: c[1:] for c in (l.rstrip('\n').split('\t') for l in open(H + '/versions.tsv')) if c[0] and not c[0].startswith('#')}
def edits(v):
    p = f'{H}/{v}.edits'; hx = lambda s: b'' if s == '-' else bytes.fromhex(s)
    return [(int(c[0], 16), hx(c[1]), hx(c[2]), c[3]) for c in (l.rstrip('\n').split('\t') for l in open(p)) if c[0] and not c[0].startswith('#')] if os.path.exists(p) else []
def make(v):
    T = table()
    if v not in T: sys.exit(f'unknown version {v}: ' + ' '.join(T))
    b = rd(BASE)
    if md5(b) != T['1.19f'][0]: sys.exit('the 1.19f copy is not the known one: ' + BASE)
    out, pos = [], 0
    for o, a, n, _ in sorted(edits(v)):
        if o < pos or b[o:o+len(a)] != a: sys.exit(f'edit at {o:#x} does not fit')
        out += [b[pos:o], n]; pos = o + len(a)
    r = b''.join(out) + b[pos:]
    if md5(r) != T[v][0]: sys.exit(f'{v}: result has md5 {md5(r)}, expected {T[v][0]}')
    return r
def write(p, b):
    with open(p + '.new', 'wb') as f: f.write(b)
    os.chmod(p + '.new', 0o755); os.replace(p + '.new', p)
def main(a):
    if a[:1] == ['list']:
        cur = md5(rd(TARGET))
        for v, c in table().items(): print('*' if c[0] == cur else ' ', v, *c, sep='  ')
    elif a[:1] == ['make'] and len(a) > 1:
        b = make(a[1]); p = a[2] if len(a) > 2 else f'{H}/u9_{a[1]}.exe'; write(p, b); print(p, len(b), md5(b), 'as expected')
    elif a[:1] == ['use'] and len(a) == 2:
        b = make(a[1]); old = md5(rd(TARGET))
        if old not in [c[0] for c in table().values()]: sys.exit('../u9.exe is not a known version: not overwritten')
        write(TARGET, b); print('comparison target is now', a[1], '- run build.py')
    elif a[:1] == ['edits'] and len(a) == 2:
        for o, x, n, t in edits(a[1]): print(f'{o:#x}', x.hex()[:32] or '-', '->', n.hex()[:32] or '-', t, sep='  ')
    elif a[:1] == ['diff'] and len(a) == 3:
        A, B = rd(BASE), rd(a[1]); import struct
        def rsrc(d):
            p = struct.unpack_from('<I', d, 60)[0]; n = struct.unpack_from('<H', d, p+6)[0]; o = p+24+struct.unpack_from('<H', d, p+20)[0]
            return next((struct.unpack_from('<II', d, o+40*k+16)[::-1] for k in range(n) if d[o+40*k:o+40*k+5] == b'.rsrc'))
        (ra, na), (rb, nb) = rsrc(A), rsrc(B); E = []
        if ra != rb or A[ra+na:] != B[rb+nb:]: sys.exit('sections moved: another build, not an edited 1.19f')
        i = 0
        while i < ra:
            if A[i] == B[i]: i += 1; continue
            j = i + 1
            while j < ra and A[j-1:j+4] != B[j-1:j+4]: j += 1
            j -= A[j-1] == B[j-1]; E.append((i, A[i:j], B[i:j])); i = j
        if A[ra:ra+na] != B[rb:rb+nb]: E.append((ra, A[ra:ra+na], B[rb:rb+nb]))
        if len(E) > 200: sys.exit(f'{len(E)} edits: another build, not an edited 1.19f')
        old = {o: t for o, _, _, t in edits(a[2])}
        with open(f'{H}/{a[2]}.edits', 'w') as f:
            f.write(f'# {a[2]} = 1.19f + these edits (versions.py)\n# offset\t1.19f\t{a[2]}\twhat\n')
            for o, x, y in E: f.write(f"{o:X}\t{x.hex() or '-'}\t{y.hex() or '-'}\t{old.get(o, '?')}\n")
        print(len(E), 'edits; md5 for versions.tsv:', md5(B))
    else: sys.exit(__doc__)
main(sys.argv[1:])
