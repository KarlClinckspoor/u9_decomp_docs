#!/usr/bin/env python3
"""crtnames.py LIB.. [--save]: which library function really is at each CRT address of u9.exe. The code of every public symbol in the
given VC5 libraries (relocated bytes masked) is looked up in the original; prints the manifest rows whose symbol is another one.
2026-12-23: rows are hand-written and mcheck trusts them: acos/asin were swapped, eight functions passed with the wrong call."""
import sys, re, os, struct, collections
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(HERE, 'tools'))
import mcheck
from progress import CRT_START
so = mcheck.sections(mcheck.ORIG); txt = b''
for n in range(0x2f000, 0, -0x1000):
    txt = mcheck.read_bytes(mcheck.ORIG, so, CRT_START, n)
    if txt: break
def members(d):
    p = 8
    while p + 60 <= len(d):
        h = d[p:p + 60]; n = int(h[48:58]); b = d[p + 60:p + 60 + n]; p += 60 + n + (n & 1)
        if h[:16].strip() not in (b'/', b'//'): yield b
res = collections.defaultdict(set)
for lib in [a for a in sys.argv[1:] if not a.startswith('--')]:
    for b in members(open(lib, 'rb').read()):
        if len(b) < 20 or struct.unpack_from('<H', b)[0] != 0x14c: continue
        ns, _, ps, nsy, oh, _ = struct.unpack_from('<HIIIHH', b, 2); str0 = ps + nsy * 18
        secs = []
        for i in range(ns):
            sz, ptr, rel, _, nr, _, fl = struct.unpack_from('<IIIIHHI', b, 20 + oh + 40 * i + 16); secs.append((sz, ptr, rel, nr, fl))
        syms = []; i = 0
        while i < nsy:
            e = b[ps + 18 * i:ps + 18 * i + 18]; v, s, ty, cl, aux = struct.unpack_from('<IhHBB', e, 8)
            nm = e[:8].rstrip(b'\0') if e[:4] != b'\0\0\0\0' else b[str0 + struct.unpack_from('<I', e, 4)[0]:].split(b'\0', 1)[0]
            if s > 0 and cl == 2 and secs[s - 1][4] & 0x20: syms.append((s - 1, v, nm.decode('latin1')))
            i += 1 + aux
        for s, v, nm in syms:
            # the following symbols' code belongs to the pattern too: _CIacos and _CIasin differ only behind their first 20 bytes
            sz, ptr, rel, nr, fl = secs[s]; n = min(sz - v, 220)
            code = b[ptr + v:ptr + v + n]; mask = bytearray(b'\1' * n)
            for r in range(nr):
                ra = struct.unpack_from('<I', b, rel + 10 * r)[0] - v
                for q in range(4):
                    if 0 <= ra + q < n: mask[ra + q] = 0
            if sum(mask) < 10: continue
            pat = b''.join(re.escape(bytes([c])) if m else b'.' for c, m in zip(code, mask))
            hit = [m.start() for m in re.finditer(pat, txt, re.S)]
            for h in hit[:6]: res[CRT_START + h].add((nm, len(hit), sum(mask)))
print(os.path.basename(sys.argv[1]), 'CRT bytes', len(txt), 'identified', len(res))
if '--save' in sys.argv:                 # config/crt_names.tsv: read by rowcheck.py
    with open(os.path.join(HERE, 'config', 'crt_names.tsv'), 'w') as f:
        f.write('# address\tlibrary names with exactly this code (crtnames.py --save, VC5 SP3 LIBCMT)\n')
        for a in sorted(res): f.write(f"{a:08X}\t{' '.join(sorted(n for n, *_ in res[a]))}\n")
seen = set()
for l in open(os.path.join(HERE, 'config', 'manifest.tsv')):
    c = l.rstrip('\n').split('\t')
    if len(c) < 5 or not re.fullmatch('[0-9A-Fa-f]{8}', c[2]): continue
    a = int(c[2], 16)
    if CRT_START <= a < 0x740000 and (a, c[4]) not in seen:
        seen.add((a, c[4])); real = res.get(a)
        if not real: print('NOT IDENTIFIED', c[2], c[4])
        elif not any(n == c[4] for n, *_ in real): print('OTHER NAME', c[2], c[4], sorted(real)[:4])
