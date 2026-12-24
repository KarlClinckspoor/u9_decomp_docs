#!/usr/bin/env python3
"""respell_sweep.py [--max-diff 12] [--secs 90] [--par 3] [--extra DIR] [--list] [HEX..]  (2026-12-22)
Runs c2trace/respell.py over the best saved body of every open near miss (equiv_open.tsv, model_eval/misses, --extra DIR/<HEX>/scratch).
No workers, no budget, nothing is posted. Improved bodies go to model_eval/respell/<HEX>.cpp, one line each in model_eval/respell/results.tsv
(hex, before, after, total, folder/file, steps); functions already in results.tsv with the same source are skipped, so it can be restarted."""
import csv, glob, hashlib, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
ME = os.path.dirname(os.path.abspath(__file__)); U = os.path.dirname(ME); PY = sys.executable; OUT = ME + '/respell'; RES = OUT + '/results.tsv'
a = sys.argv[1:]; val = lambda k, d: a[a.index(k) + 1] if k in a else d
MAXD, SECS, PAR, EXTRA = int(val('--max-diff', 12)), val('--secs', '90'), int(val('--par', 3)), val('--extra', '')
only = {x.upper() for x in a if re.fullmatch(r'[0-9A-Fa-f]{6}', x)}
from nearjobs import jobs_of
jobs = jobs_of(EXTRA)
jobs = {h: v for h, v in jobs.items() if not only or h in only}
key = lambda h: hashlib.md5(open('/'.join(jobs[h]), 'rb').read()).hexdigest()[:10]
done = {tuple(l.split('\t')[:2]) for l in open(RES)} if os.path.exists(RES) else set()
FIRST = OUT + '/first.tsv'                                       # cache of the quick.py pass: hex, source hash, differences (0 identical, 998 no compile)
seen = {tuple(l.split('\t')[:2]): int(l.split('\t')[2]) for l in open(FIRST)} if os.path.exists(FIRST) else {}
def first(h):
    d, f = jobs[h]; k = key(h)
    if (h, k) in seen: return h, seen[h, k]
    n = first1(h, d, f)
    with open(FIRST, 'a') as w: w.write(f'{h}\t{k}\t{n}\n')
    return h, n
def first1(h, d, f):
    try: o = subprocess.run([PY, U + '/c2trace/quick.py', h, f], cwd=d, capture_output=True, text=True, timeout=90, env=dict(os.environ, QNOAUTO='1')).stdout
    except subprocess.TimeoutExpired: return 999
    m = re.search(r'(\d+) of (\d+) instructions differ', o); return 0 if 'IDENTICAL' in o else max(1, int(m[1])) if m else 998
def one(j):
    h, n = j; d, f = jobs[h]; g = f'{d}/{f[:-4]}_rs.cpp'; k = key(h)
    try: o = subprocess.run([PY, U + '/c2trace/respell.py', h, f, '--secs', SECS, '--jobs', '1'], cwd=d, capture_output=True, text=True, timeout=float(SECS) * 3 + 120); o = o.stdout + o.stderr[-300:]
    except subprocess.TimeoutExpired: o = 'TIMEOUT'
    st = re.search(r': (\d+) of (\d+) differ at', o); b = re.search(r'best: (\d+) differ', o)
    steps = ' | '.join(re.findall(r'^    (\w+: .*)', o, re.M)) if b else o.strip().splitlines()[-1].strip()[:120] if o.strip() else 'no output'
    if b and os.path.exists(g): shutil.move(g, f'{OUT}/{h}.cpp')
    line = '\t'.join([h, k, st[1] if st else '?', b[1] if b else st[1] if st else '?', st[2] if st else '?', os.path.relpath(d, U) + '/' + f, steps])
    with open(RES, 'a') as w: w.write(line + '\n')
    if b: print('BETTER' if b[1] != '0' else 'SOLVED', line, flush=True)
with ThreadPoolExecutor(4) as e: R = list(e.map(first, [h for h in jobs if (h, key(h)) not in done]))
q = sorted((r for r in R if 0 < r[1] <= MAXD), key=lambda r: r[1])
print(f"{len(jobs)} saved near misses, {len(R)} new; {sum(r[1] == 998 for r in R)} do not compile, {sum(r[1] > MAXD and r[1] < 998 for r in R)} over {MAXD} differences; identical already: {' '.join(h for h, n in R if n == 0) or 'none'}; to do: {len(q)}", flush=True)
if '--list' in a: print(q); sys.exit()
with ThreadPoolExecutor(PAR) as e: list(e.map(one, q))
print('done')
