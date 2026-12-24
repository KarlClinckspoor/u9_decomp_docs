#!/usr/bin/env python3
"""classpack_prep.py BATCH N [--max-bytes B] [--list] [--force] : package N bundles of whole small classes for Sonnet workers
(prompt_classpack.md). Bundles come from class_packs.tsv (match/classpack.py); a bundle is taken only if every function in
it is untried (no earlier prompt or attempt), every pack in it is a named class, and its size <= --max-bytes (default 9000).
Ranking: packs with a header first, then by the share of certain/find class sources, then smaller first.

Per run: scratch/ gets a copy of each class's existing header (include/cls/...), and scratch/Pk_<RID>.h (the run header
cycle.py post looks for) includes every class header of the bundle, so promote_class.py copies the extended headers back
to include/cls/ (the post's build then checks that the classes' matched methods still pass).
Writes prompt_<RID>_sonnet.md, match_eval_<RID>_sonnet (BUDGET = 2 x functions + 3) and cycle_<BATCH>.tsv."""
import sys, os, re, glob, csv, shutil, collections
ME = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, ME); import cycle
batch, n = sys.argv[1], int(sys.argv[2])
MAXB = int(sys.argv[sys.argv.index('--max-bytes') + 1]) if '--max-bytes' in sys.argv else 9000

att = set()
for f in glob.glob(ME + '/prompt_*.md'): att |= {int(x, 16) for x in re.findall(r'0x00([0-9A-Fa-f]{6})\b', open(f, errors='replace').read())}
for f in glob.glob(cycle.U9E + '/match_eval_*/attempts.csv'):
    for l in open(f, errors='replace'):
        m = re.search(r',FUN_00([0-9a-fA-F]{6}),', l)
        if m: att.add(int(m.group(1), 16))

packs = list(csv.DictReader(open(ME + '/class_packs.tsv'), delimiter='\t'))
def sheet(p): return open(f"{ME}/work/packs/{p}.md").read()
def rows(p): return [(int(a, 16), int(s), c, k) for a, s, c, k in re.findall(r'^\| ([0-9A-F]+) \| (\d+) \| (\S+) \| (\S+) \|$', sheet(p), re.M)]
_rows_all = rows
def rows(p): return [r for r in _rows_all(p) if '--fresh-only' not in sys.argv or r[0] not in att]
def headers(p):
    m = re.search(r'^Headers: (.*)$', sheet(p), re.M)
    return re.findall(r'include/(\S+?\.h)', m.group(1)) if m else []
PACKMAX = int(sys.argv[sys.argv.index('--pack-max') + 1]) if '--pack-max' in sys.argv else 2048
FRESH = '--fresh-only' in sys.argv      # 2026-12-21: keep only a pack's untried functions (default: skip a partly tried pack)
EXCL = sys.argv[sys.argv.index('--exclude') + 1] if '--exclude' in sys.argv else ''   # class-name regex kept out (a big-class worker has them)
fresh = []
for p in packs:                                   # whole small named-class packs whose functions are all untried
    if p['kind'] != 'class': continue
    if EXCL and re.search(EXCL, p['classes']): continue
    R = rows(p['pack'])
    if sum(r[1] for r in R) > PACKMAX: continue
    if R and not any(r[0] in att for r in R): fresh.append((min(r[0] for r in R), p, R))
fresh.sort(key=lambda x: x[0])
cands = []; cur = []
def flush():
    if not cur: return
    ps = [x[1] for x in cur]; R = [r for x in cur for r in x[2]]; size = sum(r[1] for r in R)
    sure = sum(r[1] for r in R if (r[3] in ('certain', 'find') or r[3] >= 'sweep90' and r[3][:5] == 'sweep')) / max(size, 1)
    hdr = sum(1 for p in ps if p['header'] == 'yes') / len(ps)
    cands.append((-round(hdr, 1), -round(sure, 1), -size, 'b%X' % cur[0][0], ps, R))
for x in fresh:
    sz = sum(r[1] for r in x[2]); cs = sum(r[1] for y in cur for r in y[2]); cn = sum(len(y[2]) for y in cur)
    if cur and (cs + sz > MAXB or cn + len(x[2]) > 14 or x[0] - cur[-1][0] > 0x20000): flush(); cur = []
    cur.append(x)
flush()
cands = [c for c in cands if -c[2] >= 1500]          # tiny bundles waste a worker's setup
cands.sort()
print(len(cands), 'bundles qualify,', sum(len(c[5]) for c in cands), 'functions,', -sum(c[2] for c in cands), 'B')
if '--list' in sys.argv:
    for c in cands[:n]: print(c[3], len(c[5]), 'functions', -c[2], 'B', 'header %.0f%%' % (-100 * c[0]), 'sure %.0f%%' % (-100 * c[1]), ','.join(p['classes'] for p in c[4])[:110])
    sys.exit()
live = glob.glob(f"{cycle.U9E}/match_eval_{batch}[a-z]_sonnet") + glob.glob(f"{ME}/cycle_{batch}.tsv")
if live and '--force' not in sys.argv: sys.exit(f"classpack_prep: batch {batch} already exists ({len(live)} folders/files); use a new batch name, or --force")
cycle.batch_lock(f'classpack_prep {batch}')
if os.path.exists(f"{cycle.U9E}/match_eval_snapshot"): shutil.rmtree(f"{cycle.U9E}/match_eval_snapshot")
print(cycle.sh(f"bash {ME}/make_snapshot.sh").strip().splitlines()[-1])
out = []
for i, c in enumerate(cands[:n]):
    rid = batch + 'abcdefghijklmnopqrstuvwxyz'[i]; run = f"{cycle.U9E}/match_eval_{rid}_sonnet"; ps, R = c[4], c[5]
    budget = 2 * len(R) + 3
    texts = []; hs = []
    for p in ps:
        t = sheet(p['pack']).rstrip('\n')
        if FRESH:
            keep = {r[0] for r in rows(p['pack'])}
            t = '\n'.join(l for l in t.split('\n') if not re.match(r'^\| [0-9A-F]+ \|', l) or int(l.split()[1], 16) in keep)
            t = re.sub(r'\((\d+) functions, (\d+) B\)', '(%d open functions for you, %d B)' % (len(keep), sum(r[1] for r in rows(p['pack']))), t, count=1)
        t = re.sub(r'^# ', '### ', t, flags=re.M)
        t = re.sub(r'^\| ([0-9A-F]+) \| (\d+) \|', lambda m: '| 0x00%s | %s |' % (m.group(1), m.group(2)), t, flags=re.M)
        t += '\nfunc row names: ' + ', '.join('FUN_%08x' % r[0] for r in rows(p['pack']))
        hs += [h for h in headers(p['pack']) if h not in hs]
        texts.append(t)
    new = [x for p in ps for x in p['classes'].split(',') if p['header'] != 'yes']
    shared = [h for h in hs if not h.startswith('cls/')]
    if shared: texts.append('Shared headers (include as `#include "' + '", "'.join(shared) + '"`; do not change them): ' + ', '.join(shared))
    if new: texts.append('Classes without a header yet: ' + ', '.join(new) + ' -> write scratch/<Class>.h for each (that exact name).')
    s = open(ME + '/prompt_classpack.md').read()
    for k, v in (('{RUNDIR}', run), ('{BUDGET}', str(budget)), ('{BUNDLE}', f"{rid} ({len(R)} functions, {-c[2]} B)"), ('{PACKS}', '\n\n'.join(texts))):
        s = s.replace(k, v)
    open(f"{ME}/prompt_{rid}_sonnet.md", 'w').write(s)
    print(cycle.sh(f"bash {ME}/make_run.sh {rid}_sonnet").strip()[-60:])
    os.makedirs(run + '/scratch', exist_ok=True)
    inc = []
    for h in hs:                                     # existing headers: copy into scratch (the worker extends the copy)
        src = os.path.join(cycle.M, 'include', h); base = os.path.basename(h)
        if h.startswith('cls/') and os.path.exists(src): shutil.copy(src, os.path.join(run, 'scratch', base)); inc.append(base)
    inc += [x + '.h' for x in new if x + '.h' not in inc]
    open(f"{run}/scratch/Pk_{rid}.h", 'w').write(f"/* {rid}: class pack run header (classpack_prep.py); the class headers it includes are promoted */\n#pragma once\n"
                                                + ''.join(f'#include "{h}"\n' for h in inc))
    open(run + '/BUDGET', 'w').write(f"{budget}\n"); out.append((rid, f"Pk_{rid}"))
    print(rid, c[3], len(R), 'functions', -c[2], 'B, budget', budget, 'headers', ','.join(inc))
open(f"{ME}/cycle_{batch}.tsv", 'w').write(''.join('\t'.join(r) + '\n' for r in out))
