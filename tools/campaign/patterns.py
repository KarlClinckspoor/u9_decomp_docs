#!/usr/bin/env python3
"""patterns.py [--extra DIR] [--max-diff 40] [--min 3] [--par 3] [KIND]  (2026-12-22)
Groups all open near misses by the rule their difference points to (hints of c2trace/quick.py), so that ONE worker can get every function
with the same sign (night.py --idiom A,B,C). The hints are cached in model_eval/respell/hints.tsv. Whole classes stay together (maintainer rule):
a class with functions in two groups is put in the group where it has most; classes are shown in brackets. KIND: list only that group."""
import os, re, subprocess, sys, hashlib, collections
from concurrent.futures import ThreadPoolExecutor
from nearjobs import jobs_of, U, ME
a = sys.argv[1:]; val = lambda k, d: a[a.index(k) + 1] if k in a else d
kindarg = [x for i, x in enumerate(a) if x[:2] != '--' and (i == 0 or a[i - 1][:2] != '--')]
GENERIC = {'OTHER', 'RELOAD', 'KEPT', 'FRAME', 'SCOPE'}                    # say little about the source: used only when nothing better is there
J = jobs_of(val('--extra', '')); CF = ME + '/respell/hints.tsv'; H = {}
TOOL = hashlib.md5(b''.join(open(f'{U}/c2trace/{f}', 'rb').read() for f in ('classify.py', 'argcheck.py'))).hexdigest()[:6]   # new hints: ask again
if os.path.exists(CF):
    for l in open(CF):
        c = l.rstrip('\n').split('\t'); H[tuple(c[:3])] = (int(c[3]), c[4].split(',') if c[4] else [], c[5])
def one(h):
    d, f = J[h]; k = (h, hashlib.md5(open(f'{d}/{f}', 'rb').read()).hexdigest()[:10], TOOL)
    if k in H: return h, H[k]
    try: o = subprocess.run([sys.executable, U + '/c2trace/quick.py', h, f], cwd=d, capture_output=True, text=True, timeout=90, env=dict(os.environ, QNOAUTO='1')).stdout
    except subprocess.TimeoutExpired: o = ''
    m = re.search(r': (\S+): (\d+) of', o); n = 0 if 'IDENTICAL' in o else max(1, int(m[2])) if m else 998
    ks = list(dict.fromkeys(re.findall(r'^  hint: ([A-Z/]+)', o, re.M))); c = re.match(r'\?+[^@]*@(\w+)@@[^Y]', m[1]) or re.match(r'\?\?[01](\w+)@@', m[1]) if m else None   # free functions: the file name
    v = (n, ks, c[1] if c else os.path.basename(f))
    with open(CF, 'a') as w: w.write('\t'.join([*k, str(n), ','.join(ks), v[2]]) + '\n')
    return h, v
with ThreadPoolExecutor(int(val('--par', 3))) as e: R = dict(e.map(one, J))
R = {h: v for h, v in R.items() if 0 < v[0] <= int(val('--max-diff', 40))}
cnt = collections.Counter(k for v in R.values() for k in v[1] if k not in GENERIC)
kind = {h: max([k for k in v[1] if k not in GENERIC] or v[1] or ['OTHER'], key=lambda k: (k not in ('EHMAP', 'REGS', 'ORDER'), -cnt[k])) for h, v in R.items()}   # the rarest sign says most
cl = collections.defaultdict(list)
for h in R: cl[R[h][2]].append(h)
for hs in cl.values():                                                       # one class, one group
    k = collections.Counter(kind[h] for h in hs).most_common(1)[0][0]
    for h in hs: kind[h] = k
G = collections.defaultdict(list)
for h in R: G[kind[h]].append(h)
for k, hs in sorted(G.items(), key=lambda z: -len(z[1])):
    if (kindarg and k not in kindarg) or (not kindarg and len(hs) < int(val('--min', 3))): continue
    by = collections.defaultdict(list)
    for h in sorted(hs, key=lambda h: R[h][0]): by[R[h][2]].append(h)
    print(f'{k}: {len(hs)} functions in {len(by)} classes\n   ' + '  '.join(f"[{c}] " + ' '.join(f'{h}({R[h][0]})' for h in v) for c, v in by.items()))
    print(f"   night.py ... --idiom {','.join(h for v in by.values() for h in v)}\n")
