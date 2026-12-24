#!/usr/bin/env python3
"""night.py: groups of 12 workers in three tiers (maintainer request 2026-12-21), posted together by cycle.py post <BATCH>.

  night.py prep <BATCH> [E M H] [--hard Class1,Class2] [--idiom A,B/C,D] [--opus: bigger tasks] [--busy O1: groups not posted yet] [--list]
      default 6 easy, 4 medium, 2 hard. whole classes only: all open functions of a class go to one worker.
      easy: every open function < 600 B; medium: largest <= 2000 B, total <= 7000 B; hard: one bigger class alone (prompt_bigclass.md). When easy runs out, medium fills it.
      Inside a group no class header and no function goes to two workers, so any six can run at once.
      Order in cycle_<BATCH>.tsv: a-f are the first wave (3 easy, 2 medium, 1 hard), the rest is the refill queue.
  night.py miss <RID>...        behaviour check of every function of these runs without a PASS: best file by quick.py, then
      behave.py; keeps model_eval/misses/<HEX>.cpp/.tsv and model_eval/behaviour/00<HEX>.md for the next worker."""
import sys, os, re, glob, csv, shutil, subprocess, collections
from concurrent.futures import ThreadPoolExecutor
ME = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, ME); import cycle
U, M, PY = cycle.U9E, cycle.M, sys.executable
MISS = f"{ME}/misses"; os.makedirs(MISS, exist_ok=True)
ROW = re.compile(r'^\| ([0-9A-F]+) \| (\d+) \| (\S+) \| (\S+) \|$', re.M)

import threading
SEM = threading.Semaphore(4)       # compiles at once, over all misses (4 cores)
def run(cmd, cwd, t):
    try: return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=t, env=dict(os.environ, QNOAUTO='1')).stdout
    except subprocess.TimeoutExpired as e: return (e.stdout or b'').decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')
def rowfile(f, hx):
    d = os.path.dirname(f)
    for t in [f[:-4] + '.tsv', *(f"{d}/{p}{hx}{s}.tsv" for p in ('', '00') for s in ('', '_best', '_prev')), *glob.glob(f"{d}/*.tsv")]:
        if os.path.exists(t) and re.search(r'^func\t[^\t]*\t(0x)?0*%s\t' % hx, open(t, errors='replace').read(), re.M | re.I): return t
def best(hx, dirs, only=None):
    """(differences, total, file) of the best attempt in these run folders"""
    r = []
    for d in dirs:
        fs = [f for f in glob.glob(f"{d}/scratch/*{hx}*.cpp") + glob.glob(f"{d}/scratch/*{hx.lower()}*.cpp") if not os.path.basename(f).startswith('all')]
        fs = sorted(set(fs), key=os.path.getmtime)[-60:]                 # every version: the newest is often not the best (5012D0)
        fs = [f for f in fs if rowfile(f, hx) and (not only or f == only)]
        def one(c):
            with SEM: return run([PY, '../c2trace/quick.py', hx, *(os.path.relpath(f, d) for f in c)], d, 60)
        with ThreadPoolExecutor(4) as ex: outs = list(ex.map(one, [fs[i::4] for i in range(4) if fs[i::4]]))
        for m in re.finditer(r'^(\S+\.cpp): .*?(\d+) of (\d+) instructions differ', '\n'.join(outs), re.M): r.append((int(m[2]), int(m[3]), os.path.join(d, m[1])))
    named = [x for x in r if os.path.basename(x[2]).lower() in (f'{hx}_best.cpp'.lower(), f'00{hx}_best.cpp'.lower())]   # the worker's own choice: other files may be diagnostics (57CD10_s)
    return min(named or r) if r else None
def passed(d):
    s = set(); nm = {}                                # row name -> VA (UAM_vf070)
    for t in glob.glob(d + '/scratch/*.tsv'):
        for c in (l.split('\t') for l in open(t, errors='replace')):
            if c[0] == 'func' and len(c) > 2: nm[c[1]] = c[2][-6:].upper()
    for f in glob.glob(d + '/attempts.csv'):
        for l in csv.DictReader(open(f, errors='replace')):
            m = re.search(r'([0-9a-fA-F]{6})$', l.get('function') or '')
            if l.get('result') == 'PASS' and (m or l.get('function') in nm): s.add(nm.get(l['function']) or m[1].upper())
    return s
def check(hx, dirs):
    r = check1(hx, dirs, None)
    if '| DIFF' in r:                       # the file with the fewest differences may be an older one with a known fault (4F0F20): try the worker's final file
        fin = [f for d in dirs for f in glob.glob(f"{d}/scratch/{hx}.cpp") if not r.endswith(os.path.relpath(f, U))]
        if fin:
            r2 = check1(hx, dirs, fin[-1])
            return r2 if '| DIFF' not in r2 and 'NO VERDICT' not in r2 and 'not checked' not in r2 else check1(hx, dirs, None)
    return r
def saved_rank(hx):
    """(differences, verdict) of the miss saved in model_eval/misses for hx: its .rank file, else its last line in log.txt"""
    try:
        c = open(f"{MISS}/{hx}.rank").read().split('\t'); return int(c[0]), c[1]
    except (OSError, ValueError, IndexError): pass
    r = None
    try:
        for l in open(f"{MISS}/log.txt", errors='replace'):
            m = re.match(r'\S+\t%s: (\d+) of \d+ differ \| (\S+) \|(?! kept the earlier)' % hx, l)
            if m: r = (int(m[1]), m[2])
    except OSError: pass
    return r
def check1(hx, dirs, only):
    b = best(hx, dirs, only)
    if not b:
        return f"{hx}: no file that compiles with a func row; not checked"
    f = b[2]; d = os.path.dirname(os.path.dirname(f)); t = rowfile(f, hx)
    md = f"{ME}/behaviour/00{hx}.md"
    out = run([PY, f"{M}/behave.py", hx, f, *(['--rows', t] if t else []), '--secs', '8', '--md', md + '.new'], d, 90)
    v = re.search(r'^# .*?: (\S+)', out, re.M); c = re.search(r'^Reached.*', out, re.M)
    # review 2026-12-22: a later run's miss replaced a closer earlier one (4F3CE0: 19 differences, then 26). Keep the better:
    # wrong logic (DIFF) loses to right logic, then fewer differences wins.
    rank = lambda n, vd: (1 if vd.startswith('DIFF') else 0, n)
    old = saved_rank(hx)
    if old and os.path.exists(f"{MISS}/{hx}.cpp") and rank(*old) < rank(b[0], v[1] if v else 'DIFF'):
        if os.path.exists(md + '.new'): os.remove(md + '.new')
        return f"{hx}: {b[0]} of {b[1]} differ | {v[1] if v else 'NO VERDICT'} | kept the earlier saved miss ({old[0]} differ, {old[1]}) | {os.path.relpath(f, U)}"
    if os.path.exists(md + '.new'): os.replace(md + '.new', md)
    open(f"{MISS}/{hx}.rank", 'w').write(f"{b[0]}\t{v[1] if v else 'NO VERDICT'}\t{os.path.relpath(f, U)}\n")
    shutil.copy(f, f"{MISS}/{hx}.cpp")
    if t: shutil.copy(t, f"{MISS}/{hx}.tsv")
    for h in re.findall(r'#include "(?:\.\./scratch/)?([^"/]+\.h)"', open(f, errors='replace').read()):
        if os.path.exists(f"{d}/scratch/{h}"): os.makedirs(f"{MISS}/{hx}_h", exist_ok=True); shutil.copy(f"{d}/scratch/{h}", f"{MISS}/{hx}_h/")
    line = f"{hx}: {b[0]} of {b[1]} differ | {v[1] if v else 'NO VERDICT'} | {c[0][:110] if c else ''} | {os.path.relpath(f, U)}"
    return line

def prompt_vas(rid): return sorted({x.upper() for x in re.findall(r'^\|(?: \d+ \|)? 0x00([0-9A-Fa-f]{6}) \|', open(f"{ME}/prompt_{rid}_sonnet.md").read(), re.M)})
if sys.argv[1] == 'miss':
    jobs = []
    for rid in sys.argv[2:]:
        d = f"{U}/match_eval_{rid}_sonnet"; ok = passed(d)
        jobs += [(rid, v, [d]) for v in prompt_vas(rid) if v not in ok]
    def one(j):
        r = f"{j[0]}\t{check(j[1], j[2])}"; open(f"{MISS}/log.txt", 'a').write(r + '\n'); print(r, flush=True)
    print(len(jobs), 'misses:', ' '.join(j[1] for j in jobs), flush=True)
    with ThreadPoolExecutor(3) as ex: list(ex.map(one, jobs))
    sys.exit()

# ---- prep
if len(sys.argv) < 3 or sys.argv[2].startswith('-'): raise SystemExit(__doc__)
batch = sys.argv[2]; nums = [int(x) for x in sys.argv[3:6] if x.isdigit()]; E, MED, H = nums if len(nums) == 3 else (6, 4, 2)
arg = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else ''
hard_classes = [x for x in arg('--hard').split(',') if x]
att = set()
for f in glob.glob(ME + '/prompt_*.md'): att |= {x.upper() for x in re.findall(r'0x00([0-9A-Fa-f]{6})\b', open(f, errors='replace').read())}
for f in glob.glob(U + '/match_eval_*/attempts.csv'):
    for l in open(f, errors='replace'):
        m = re.search(r',FUN_00([0-9a-fA-F]{6}),', l)
        if m: att.add(m[1].upper())
NAMES = '\n'.join(e.upper() for d in glob.glob(U + '/match_eval_*/scratch') for e in os.listdir(d) if e.endswith('.cpp'))   # one listing, not a glob per function
def wrote(v):     # a function a worker skipped without writing a body is still untried (N1e: 4EB490, 4E5210)
    return v.upper() in NAMES
for f in glob.glob(ME + '/prompt_N*.md') + glob.glob(ME + '/prompt_S11*.md'):
    for v in re.findall(r'^\|(?: \d+ \|)? 0x00([0-9A-Fa-f]{6}) \|', open(f).read(), re.M):
        if v.upper() in att and not wrote(v.upper()): att.discard(v.upper())
done = {c[2].upper()[-6:] for c in (l.rstrip('\n').split('\t') for l in open(M + '/manifest.tsv')) if c[0] == 'func'}
P = {}; F = []
for p in csv.DictReader(open(ME + '/class_packs.tsv'), delimiter='\t'):
    t = open(f"{ME}/work/packs/{p['pack']}.md").read(); m = re.search(r'^Headers: (.*)$', t, re.M)
    P[p['pack']] = dict(p, text=t, hs=[h for h in re.findall(r'include/(\S+?\.h)', m[1])] if m and p['header'] == 'yes' else [])
    F += [dict(va=a, size=int(s), cls=c, src=k, pack=p['pack'], kind=p['kind']) for a, s, c, k in ROW.findall(t) if a not in done]
claimed_h, claimed_v = set(), set()
FAM = r'UAM|MovementCon|MoveCon'
def hset(f): return {h for h in P[f['pack']]['hs'] if h.startswith('cls/')} | {'cls/' + f['cls'] + '.h'}
def free(f, allow_fam=False): return f['va'] not in claimed_v and not (hset(f) & claimed_h) and (allow_fam or not re.search(FAM, P[f['pack']]['classes']))
# Whole classes (maintainer, 2026-12-21): all open functions of a class, earlier misses included, go to ONE worker. A class over the cap
# gets a worker of its own, and its rest waits for a later group (never two workers at once: the header claim). Regions are
# not classes: their functions are independent and may be cut anywhere.
OPUS = '--opus' in sys.argv                # bigger tasks for Opus 5.6 workers (maintainer, 2026-12-22, until 2026-12-25)
CAPN, CAPB, FMAX = (26, 13000, 12500) if OPUS else (14, 7000, 4500)
ASM = {'5E20E0'}                          # hand-written assembly, not for a worker (N2j)
ASM |= {l[2:8].upper() for l in open(U + '/index/asm_functions.tsv') if re.match(r'00[0-9A-Fa-f]{6}\t', l)}   # counted as assembly (maintainer 2026-12-22)
ASM |= {x.upper() for x in arg('--skip').split(',') if x}      # given to a worker of their own (conversations, O4)
F = [f for f in F if f['va'].upper()[-6:] not in ASM]
units = collections.OrderedDict()
for f in sorted(F, key=lambda f: f['va']):
    if f['kind'] == 'region' and f['va'] in att: continue          # earlier free-function misses: later, see 'again'
    units.setdefault((f['kind'] == 'region' and f['pack'] or '') + f['cls'], []).append(f)
def tier(v):
    big = max(f['size'] for f in v); tot = sum(f['size'] for f in v)
    return 'easy' if big < 600 and sum(f['va'] in att for f in v) * 3 <= len(v) else 'medium' if big <= 2000 and tot <= CAPB else 'hard'
HOLD = {'57EF00', '57B9D0', '5805A0'}      # two sessions without progress: trace with c2trace first
def cut(v):
    """what one session takes of an oversized class: misses and small functions first, nothing over FMAX"""
    r = []
    for f in sorted((f for f in v if f['size'] <= FMAX and f['va'].upper()[-6:] not in HOLD), key=lambda f: (not os.path.exists(f"{ME}/bigclass/{f['cls']}/{f['va']}_best.cpp"), f['size'])):   # with notes of the last session first
        if len(r) < CAPN and sum(x['size'] for x in r) + f['size'] <= CAPB: r.append(f)
    return r
def ok(v): return bool(v) and not any(f['va'] in claimed_v for f in v) and not (set().union(*map(hset, v)) & claimed_h) and not any(re.search(FAM, f['cls']) for f in v)
def claim(b):
    for f in b: claimed_v.add(f['va']); claimed_h.update(hset(f))
T = {'easy': [], 'medium': []}
for k, v in units.items():
    if v[0]['kind'] == 'region':                                    # free functions: split by size
        for t, sel in (('easy', [f for f in v if f['size'] < 600]), ('medium', [f for f in v if 600 <= f['size'] <= 2000])):
            for i in range(0, len(sel), 5): T[t].append(sel[i:i + 5])
    elif tier(v) in T: T[tier(v)].append(cut(v))
def bundles(t, n, spread=0x40000 if '--opus' in sys.argv else 0x20000):
    got = []; capb, minb, capn = (6000 if OPUS else 4500, 900, CAPN) if t == 'easy' else (CAPB, 2000, CAPN)
    while len(got) < n:
        us = sorted((v for v in T[t] if ok(v)), key=lambda v: v[0]['va']); cand = []
        for i in range(len(us)):
            b, hs = [], set()
            for v in us[i:]:
                if int(v[0]['va'], 16) - int(us[i][0]['va'], 16) > spread: break
                if (v[0]['kind'] == 'region') != (us[i][0]['kind'] == 'region'): continue
                if (not b or v[0]['kind'] == 'region' or any(x['va'] not in att for x in v) or t == 'medium' and all(x['va'] in att for x in b)) and (not b or len(b) + len(v) <= capn) and sum(x['size'] for x in b + v) <= capb: b = b + v
            size = sum(x['size'] for x in b); sure = sum(1 for x in b if x['src'] in ('certain', 'find') or x['src'].startswith('sweep9')) / len(b)
            if size >= minb: cand.append((.5 * sure + {'class': .5, 'anon': .3}.get(b[0]['kind'], -1.5 if t == 'medium' else 0) + min(size, capb) / capb + len(b) / capn * .5 + 2 * sum(x['size'] for x in b if x['va'] not in att) / size, i, b))   # untried code first
        if not cand: break
        b = max(cand)[2]; got.append(b); claim(b)
    return got
for bb in [x for x in arg('--busy').split(',') if x]:                 # groups still running or not posted: their functions, classes and class headers are taken
    for q in glob.glob(f"{ME}/prompt_{bb}[a-z]_sonnet.md"):
        va = set(re.findall(r'0x00([0-9A-Fa-f]{6})\b', open(q).read())); claimed_v |= {v.upper() for v in va} | va
        for f in F:
            if f['va'].upper()[-6:] in claimed_v and f['kind'] != 'region': claimed_h |= hset(f)
        for h in glob.glob(f"{U}/match_eval_{os.path.basename(q)[7:-10]}_sonnet/scratch/*.h"):
            b = os.path.basename(h)
            if os.path.exists(f"{M}/include/cls/{b}") or b.startswith(('Class_', 'Anon_')): claimed_h.add('cls/' + b)
if '--list' in sys.argv:
    for k, v in sorted(units.items(), key=lambda kv: -sum(f['size'] for f in kv[1])):
        if v[0]['kind'] != 'region' and tier(v) == 'hard': print('  hard class', v[0]['cls'], len(v), 'fns', sum(f['size'] for f in v), 'B, largest', max(f['size'] for f in v), 'tried', sum(f['va'] in att for f in v), '' if ok(v) else 'BUSY/held')
hard = []
for c in hard_classes:
    v = [f for f in F if f['cls'] == c]
    if len(hard) < H and v and not any(hset(f) & claimed_h for f in v):
        b = cut(v)
        if b: hard.append(b); claim(b)
        else: print(f"  {c}: every open function is over {FMAX} B or on hold, no run")
idioms = [[f for f in F if f['va'].upper()[-6:] in set(g.upper().split(','))] for g in arg('--idiom').split('/') if g]   # A,B/C,D: functions of several classes that wait for one compiler pattern, one worker per group
for g in idioms: claim(g)
easy = bundles('easy', E); med = bundles('medium', MED - len(idioms) + E - len(easy))
med = idioms + med
q = {'easy': list(easy), 'medium': list(med), 'hard': list(hard)}; order = []
while any(q.values()):
    for k, n in (('easy', 3), ('medium', 2), ('hard', 1)):
        for _ in range(n):
            if q[k]: order.append((k, q[k].pop(0)))
for i, (k, b) in enumerate(order):
    print(f"{batch}{chr(97 + i)} {k:6} {len(b):2} fns {sum(x['size'] for x in b):5} B  tried {sum(x['va'] in att for x in b)}  " + f"{len(set(x['cls'] for x in b))} cls: " + ','.join(dict.fromkeys(x['cls'] for x in b))[:120])
own = collections.defaultdict(set)
for i, (k, b) in enumerate(order):
    for f in b:
        if f['kind'] != 'region': own[f['cls']].add(i)
assert all(len(v) == 1 for v in own.values()), 'a class is split between workers'
if '--list' in sys.argv:
    c = collections.Counter(); n = collections.Counter()
    for v in units.values():
        t = 'region' if v[0]['kind'] == 'region' else tier(v); c[t] += 1; n[t] += len(v)
    print('open whole classes / functions by tier:', ', '.join(f"{t} {c[t]}/{n[t]}" for t in c)); sys.exit()
if glob.glob(f"{U}/match_eval_{batch}[a-z]_sonnet"): sys.exit(f"batch {batch} exists")
cycle.batch_lock(f'night prep {batch}')
if os.path.exists(f"{U}/match_eval_snapshot"): shutil.rmtree(f"{U}/match_eval_snapshot")
print(cycle.sh(f"bash {ME}/make_snapshot.sh").strip().splitlines()[-1])
runs = sorted((d for d in glob.glob(U + '/match_eval_*_sonnet')), key=os.path.getmtime)
def prev(hx, sc):
    """copy the best earlier attempt into this run's scratch as <HEX>_prev.*; one table cell of text"""
    if not os.path.exists(f"{MISS}/{hx}.cpp"):
        ds = [d for d in runs if glob.glob(f"{d}/scratch/*{hx}*.cpp") + glob.glob(f"{d}/scratch/*{hx.lower()}*.cpp")]
        if ds: check(hx, ds[-3:])
    if not os.path.exists(f"{MISS}/{hx}.cpp"): return 'no earlier file'
    for e in ('cpp', 'tsv'):
        if os.path.exists(f"{MISS}/{hx}.{e}"): shutil.copy(f"{MISS}/{hx}.{e}", f"{sc}/{hx}_prev.{e}")
    for h in glob.glob(f"{MISS}/{hx}_h/*.h"):
        dst = f"{sc}/{os.path.basename(h)}"; pj = f"{M}/include/cls/{os.path.basename(h)}"
        if not os.path.exists(dst): shutil.copy(pj if os.path.exists(pj) else h, dst)
    r = open(f"{ME}/behaviour/00{hx}.md").read() if os.path.exists(f"{ME}/behaviour/00{hx}.md") else ''
    v = re.search(r'^# .*?: (\S+)', r, re.M)
    return f"scratch/{hx}_prev.cpp; behaviour {v[1] if v else 'not checked'} (../model_eval/behaviour/00{hx}.md)"
rows = []
for i, (k, b) in enumerate(order):
    rid = batch + chr(97 + i); rd = f"{U}/match_eval_{rid}_sonnet"; sc = rd + '/scratch'
    cycle.sh(f"bash {ME}/make_run.sh {rid}_sonnet"); os.makedirs(sc, exist_ok=True)
    packs = list(dict.fromkeys(f['pack'] for f in b)); hs = list(dict.fromkeys(h for p in packs for h in P[p]['hs'])); inc = []
    for h in hs:
        if h.startswith('cls/') and os.path.exists(f"{M}/include/{h}"): shutil.copy(f"{M}/include/{h}", sc); inc.append(h[4:])
    new = list(dict.fromkeys(f['cls'] for f in b if P[f['pack']]['header'] != 'yes')); inc += [x + '.h' for x in new]
    open(f"{sc}/Pk_{rid}.h", 'w').write(f"/* {rid}: run header (night.py); the class headers it includes are promoted */\n#pragma once\n" + ''.join(f'#include "{h}"\n' for h in inc))
    budget = 2 * len(b) + 3 if k != 'hard' and sum(f['size'] for f in b) < 4000 else max(20, 2 * len(b) + 3); open(rd + '/BUDGET', 'w').write(f"{budget}\n")
    with ThreadPoolExecutor(3) as ex: pv = dict(ex.map(lambda f: (f['va'], prev(f['va'], sc)), [f for f in b if f['va'] in att]))   # the compiles share SEM
    if k == 'hard':
        p = P[packs[0]]; tail = p['text'][p['text'].index('\nHeaders:'):] if '\nHeaders:' in p['text'] else ''
        sheet = f"## The class and this session's functions\n{b[0]['cls']}. Class headers are already copied into scratch/: include them by file name.\n{tail[:1800]}\n\n| order | VA | size | func row name | start from |\n|---|---|---:|---|---|\n" + \
            '\n'.join(f"| {j + 1} | 0x00{f['va']} | {f['size']} | FUN_00{f['va'].lower()} | {pv.get(f['va'], 'nothing yet')} |" for j, f in enumerate(b)) + \
            "\n\nCopy a _prev file to scratch/<HEX>.cpp before editing; keep the _prev files unchanged. Give every global a bss row before trusting a DIFF?."
        cp = open(ME + '/prompt_classpack.md').read(); rules = cp[cp.index('## Rules (hard)'):].replace('{RUNDIR}', rd).replace('Compile only through quick.py and try.py.', 'Compile only through quick.py, behave.py and try.py.')
        s = open(ME + '/prompt_bigclass.md').read()
        for a, v in (('{CLASS}', b[0]['cls']), ('{RUNDIR}', rd), ('{BUDGET}', str(budget)), ('{SHEET}', sheet), ('{HISTORY}', 'See the "start from" column; read ../model_eval/bigclass/' + b[0]['cls'] + '/ if it exists.'), ('../match/behave.py', 'behave.py'), ('{RULES}', rules)): s = s.replace(a, v)
    else:
        texts = []
        for p in packs:
            keep = {f['va'] for f in b if f['pack'] == p}; t = P[p]['text'].rstrip('\n')
            t = '\n'.join(l for l in t.split('\n') if not re.match(r'^\| [0-9A-F]+ \|', l) or l.split()[1] in keep)
            t = re.sub(r'\((\d+) functions, (\d+) B\)', '(%d open functions for you, %d B)' % (len(keep), sum(f['size'] for f in b if f['pack'] == p)), t, count=1)
            t = re.sub(r'^# ', '### ', t, flags=re.M); t = re.sub(r'^\| ([0-9A-F]+) \| (\d+) \|', r'| 0x00\1 | \2 |', t, flags=re.M)
            texts.append(t + '\nfunc row names: ' + ', '.join('FUN_00' + f['va'].lower() for f in b if f['pack'] == p))
        sh = [h for h in hs if not h.startswith('cls/')]
        if sh: texts.append('Shared headers (include as `#include "' + '", "'.join(sh) + '"`; do not change them).')
        if new: texts.append('Without a header yet: ' + ', '.join(new) + ' -> write scratch/<Name>.h for each (that exact name). Region_* and Anon_* are only working names: '
                             'put the types your functions need there, and give each struct a name ending in the VA of the function it was written for.')
        if pv: texts.append('Earlier attempts to start from (copy to scratch/<HEX>.cpp first; the behaviour report says whether the logic is right: fix logic before instruction form):\n' + '\n'.join(f"- 0x00{a}: {v}" for a, v in pv.items()))
        s = open(ME + '/prompt_classpack.md').read()
        for a, v in (('{RUNDIR}', rd), ('{BUDGET}', str(budget)), ('{BUNDLE}', f"{rid} ({len(b)} functions, {sum(f['size'] for f in b)} B)"), ('{PACKS}', '\n\n'.join(texts))): s = s.replace(a, v)
    open(f"{ME}/prompt_{rid}_sonnet.md", 'w').write(s); rows.append((rid, 'Pk_' + rid))
open(f"{ME}/cycle_{batch}.tsv", 'w').write(''.join('\t'.join(r) + '\n' for r in rows)); print('prepared', len(rows), 'runs')
