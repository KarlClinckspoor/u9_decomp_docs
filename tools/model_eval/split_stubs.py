#!/usr/bin/env python3
"""split_stubs.py src/cls_stubs_<run>.cpp : split a promoted stubs file whose cls/ headers cannot share a TU (2026-12-21, S9:
each class-pack header carries its own ElemSlot/g_Recs model). Every line that names a type defined in exactly one of the
included cls/ headers moves to src/cls_stubs_<run>_<header>.cpp, which includes only that header (and the run's other
non-conflicting includes such as an extra scratch header). Lines that need no header stay. Run from match/."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import stubtypes
import os, re, sys
p = sys.argv[1]; L = open(p).read().split('\n')
incs = [l for l in L if re.match(r'\s*#\s*include\s+"cls/', l)]
hdr = {re.search(r'"cls/([^"]+)\.h"', l)[1]: open(f"include/cls/{re.search(r'cls/([^\"]+)', l)[1]}", errors='replace').read() for l in incs}
types = {h: set(re.findall(r'\b(?:struct|class|union)\s+(\w+)\s*(?::[^{;]*)?\{', t)) | set(re.findall(r'^\s*extern\s+[^;()]*?\b(\w+)\s*(?:\[\])?\s*;', t, re.M)) for h, t in hdr.items()}
own = {}
for h, ts in types.items():
    for t in ts: own.setdefault(t, set()).add(h)
base, parts, cur = [], {}, None
for l in L:
    if l in incs: continue
    ids = set(re.findall(r'\b[A-Za-z_]\w*\b', l))
    pick = lambda i: next(iter(own[i])) if len(own[i]) == 1 else (i if i in own[i] else None)   # several: the header named after it
    hs = sorted({pick(i) for i in ids if i in own and pick(i)})
    qm = re.search(r'\b(\w+)::(~?\w+)\s*\(', l)          # X::m(: a header that defines X and declares m wins (S9e)
    if qm:
        hm = [h for h, t in hdr.items() if qm[1] in types[h] and re.search(r'\b' + re.escape(qm[2].lstrip('~')) + r'\s*\(', t)]
        if hm: hs = [qm[1] if qm[1] in hm else hm[0]]
    if len(hs) > 1:                                    # first qualified class decides
        q = re.search(r'\b(\w+)::', l); hs = [pick(q[1])] if q and q[1] in own and pick(q[1]) else hs[:1]
    if hs: parts.setdefault(hs[0], []).append(l)
    else: base.append(l)
other = [l for l in base if re.match(r'\s*#\s*include', l)]
open(p, 'w').write('\n'.join(base).rstrip('\n') + '\n')
stem = os.path.splitext(p)[0]
for h, ls in parts.items():
    f = f"{stem}_{h.lower()}.cpp"
    open(f, 'w').write(f'/* {os.path.basename(p)} lines that need cls/{h}.h (split_stubs.py: the run\'s headers clash in one TU) */\n'
                       f'#include "cls/{h}.h"\n' + ''.join(o + '\n' for o in other) + '\n'.join(ls) + '\n')
    print(f, len(ls))
print(p, 'keeps', sum(1 for l in base if l.strip()), 'lines')

# ---- repair (2026-12-22): compile what was written; a line that fails goes to the header it compiles with (S10e, S11a: a type
# defined in two headers, or a global whose type only one header has). Forward-declare or drop nothing: what fits nowhere stays.
import subprocess, tempfile
sys.path.insert(0, '.'); import vc5
Z = lambda x: 'Z:' + os.path.abspath(x).replace('/', '\\')
def errs(f):
    """line numbers of the errors in the file itself ([] = compiles)"""
    ob = tempfile.mktemp('.obj'); r = vc5.run(['wine', vc5.CL, '/c', '/nologo'] + vc5.flags_for(f) + ['/I' + Z('include'), Z(f), '/Fo' + Z(ob)])
    ok = r.returncode == 0 and os.path.exists(ob)
    if os.path.exists(ob): os.remove(ob)
    n = sorted({int(x) for x in re.findall(re.escape(os.path.basename(f)) + r'\((\d+)\) : (?:fatal )?error', (r.stdout or '') + (r.stderr or ''))})
    return [] if ok else (n or [-1])
def fits(h, lines):
    f = tempfile.mktemp('.cpp', dir='src'); open(f, 'w').write(f'#include "cls/{h}.h"\n' + '\n'.join(lines) + '\n')
    try: return not errs(f)
    finally: os.remove(f)
def repair():
    fs = [p] + [f"{stem}_{h.lower()}.cpp" for h in hdr if os.path.exists(f"{stem}_{h.lower()}.cpp")]; moved = 0
    for f in fs:
        for _ in range(40):
            e = errs(f)
            if not e: break
            if e[0] < 1: print('repair:', f, 'error outside the file itself'); break
            T = open(f).read().split('\n'); l = T[e[0] - 1]
            if re.match(r'\s*#', l) or not re.search(r'[;}]\s*$', l): print('repair: by hand:', f, e[0], l[:120]); break
            to = next((h for h in hdr if f"{stem}_{h.lower()}.cpp" != f and fits(h, [l])), None)
            if not to:
                new = stubtypes.need(l, '\n'.join(T), f)            # types defined only in the promoted .cpp files (N1k, N2i)
                if new:
                    T[e[0] - 1:e[0] - 1] = new; open(f, 'w').write('\n'.join(T)); print('repair: declared', ' '.join(new)[:110]); continue
                print('repair: fits no header:', f, e[0], l[:120]); break
            del T[e[0] - 1]; open(f, 'w').write('\n'.join(T)); g = f"{stem}_{to.lower()}.cpp"
            if not os.path.exists(g): open(g, 'w').write(f'/* {os.path.basename(p)} lines that need cls/{to}.h (split_stubs.py) */\n#include "cls/{to}.h"\n')
            if g not in fs: fs.append(g)
            t = open(g).read(); open(g, 'w').write(t.rstrip('\n') + '\n' + l + '\n'); moved += 1; print('repair: moved to', to, ':', l[:90])
    print('repair:', moved, 'moved')
if hdr: repair()
