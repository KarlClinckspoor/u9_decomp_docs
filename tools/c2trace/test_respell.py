"""test_respell.py [N per rule] : calibration of respell.py. Takes solved bodies of the N-runs, UNDOES one known spelling so that the
function no longer matches, and checks that respell.py finds a match again. Prints per rule: found / planted. 3 at once."""
import sys, os, re, glob, subprocess, concurrent.futures as cf, collections, time
U = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); os.chdir(U); PY = sys.executable
N = int(sys.argv[1]) if len(sys.argv) > 1 else 4
UNDO = {'prodcast': (r'\((?:float|double)\)\((\w[\w>.-]* \* \w[\w>.-]*)\)', r'\1'), 'booltern': (r' \? true : false', ''),
        'floatbits': (r'\*\(float \*\)&([\w>.-]+) = \*\(float \*\)&([\w>.-]+);', r'\1 = \2;'),
        'compound': (r'(?m)^(\s*)(\w+) \+= (\w+);', r'\1\2 = \2 + \3;'), 'temp': (r'(?m)^(\s*)(\w+) (\w+) = ([^;]+);\n\s*return \3;', r'\1return \4;')}
def q(hx, f, run): return subprocess.run([PY, U + '/c2trace/quick.py', hx, f], cwd=run, capture_output=True, text=True, env=dict(os.environ, QNOAUTO='1'), timeout=200).stdout
def one(job):
    rule, f, hx = job; run = f.split('/')[0]; s = open(f, errors='replace').read(); rx, to = UNDO[rule]
    if 'IDENTICAL' not in q(hx, f[len(run) + 1:], run): return None
    for m in list(re.finditer(rx, s))[:4]:
        g = f'{run}/scratch/_tr{os.getpid()}_{hx}_{rule}.cpp'; open(g, 'w').write(s[:m.start()] + re.sub(rx, to, m[0]) + s[m.end():]); r = g[len(run) + 1:]
        try:
            o = q(hx, r, run)
            if 'differ' not in o or 'IDENTICAL' in o: continue
            t = time.time(); x = subprocess.run([PY, U + '/c2trace/respell.py', hx, r, '--secs', '60', '--jobs', '1'], cwd=run, capture_output=True, text=True, timeout=250); out = x.stdout
            return rule, hx, 'best: 0 differ' in out, round(time.time() - t), ' | '.join(l.strip() for l in out.splitlines())[:230] + x.stderr[-200:]
        finally:
            for z in (g, g[:-4] + '_rs.cpp'):
                if os.path.exists(z): os.remove(z)
    return None
if __name__ == '__main__':
    P = collections.defaultdict(list)
    for f in sorted(glob.glob('match_eval_N*_sonnet/scratch/*.cpp')):
        m = re.match(r'([0-9A-F]{6})(_final|_best)?\.cpp$', os.path.basename(f), re.I)
        if not m: continue
        s = open(f, errors='replace').read()
        for k, (rx, _) in UNDO.items():
            if re.search(rx, s): P[k].append((k, f, m[1].upper()))
    tot = collections.Counter(); hit = collections.Counter()
    def rule(k):
        for j in P[k]:
            if tot[k] >= N: break
            r = one(j)
            if r: tot[k] += 1; hit[k] += r[2]; print('ok  ' if r[2] else 'MISS', *r[:2], f'{r[3]} s', r[4], flush=True)
    with cf.ThreadPoolExecutor(3) as ex: list(ex.map(rule, UNDO))
    for k in UNDO: print(f'{k}: {hit[k]} of {tot[k]} found ({len(P[k])} files have the form)')
