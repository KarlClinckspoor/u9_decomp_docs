"""For every area run A1..A9 (and P-fix files), each function from the prompt without a PASS in attempts.csv:
pick the scratch file with the HEX in its name that quick.py rates best (<= MAXD differences), run pads.py on it with --write,
and log the result. Run from analysis/u9exe:  uv run python padsweep.py > log"""
import os, re, glob, csv, subprocess, sys
U = os.environ.get('U9E') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); MAXD = int(os.environ.get('MAXD', '40'))
PY = sys.executable
def qdiff(run, h, f):
    try:
        out = subprocess.run([PY, '../c2trace/quick.py', h, f], cwd=run, capture_output=True, text=True, timeout=300).stdout
    except subprocess.TimeoutExpired:
        return 9999, ''
    m = re.search(r'(\d+) of (\d+) instructions differ', out)
    return (int(m.group(1)) if m else 9999), out
def trypass(run, rid, h, f):
    """rows (the file's own .tsv, else all.tsv, plus the func row and autorows), then try.py; returns its last line"""
    rel = os.path.relpath(f, run); stem = f[:-4]
    src_tsv = next((x for x in [stem + '.tsv', re.sub(r'_k\d+$', '', stem) + '.tsv', run + '/scratch/all.tsv'] if os.path.exists(x)), None)
    rows = stem + '.tsv'
    txt = open(src_tsv).read() if src_tsv else ''
    q = subprocess.run([PY, '../c2trace/quick.py', h, rel], cwd=run, capture_output=True, text=True, timeout=300).stdout
    m = re.search(r': (\S+): \d+ of', q); sym = m.group(1) if m else None
    size = re.search(r'0x00%s\s+(\d+) B' % h, open(f'{U}/model_eval/prompt_{rid}_sonnet.md').read())
    fun = 'FUN_00' + h.lower()
    if sym and size and not re.search(r'^func\t%s\t' % fun, txt, re.M):
        txt = txt.rstrip('\n') + '\nfunc\t%s\t00%s\t%s\t%s\n' % (fun, h, size.group(1), sym)
    open(rows, 'w').write(txt)
    ar = subprocess.run([PY, '../c2trace/autorows.py', h, rel, '--rows', os.path.relpath(rows, run)], cwd=run,
                        capture_output=True, text=True, timeout=600).stdout
    if ar.strip(): open(rows, 'a').write(ar if ar.endswith('\n') else ar + '\n')
    t = subprocess.run([PY, 'try.py', rel, fun, '--rows', os.path.relpath(rows, run), '--note', 'orchestrator pad sweep (rules 174-178)'],
                       cwd=run, capture_output=True, text=True, timeout=1500).stdout
    last = [l for l in t.splitlines() if l.startswith(('PASS', 'FAIL', 'LINK FAIL')) or 'LNK2001' in l or 'LNK2005' in l]
    return ' | '.join(last[:4])[:400] or t.strip().splitlines()[-1:]
rids = sorted(os.path.basename(p)[7:-3] for p in glob.glob(U + '/model_eval/prompt_A[0-9]*_sonnet.md'))
rids = [r.replace('_sonnet', '') for r in rids]
only = os.environ.get('ONLY')
for rid in rids:
    if only and rid not in only.split(','): continue
    run = f'{U}/match_eval_{rid}_sonnet'
    if not os.path.isdir(run + '/scratch'): continue
    hexes = re.findall(r'0x00([0-9A-F]{6})\b', open(f'{U}/model_eval/prompt_{rid}_sonnet.md').read())
    passed = set()
    if os.path.exists(run + '/attempts.csv'):
        for r in csv.DictReader(open(run + '/attempts.csv')):
            if r.get('result') == 'PASS': passed.add(r['function'][-6:].upper())
    for h in dict.fromkeys(hexes):
        if h in passed: continue
        fs = [f for f in glob.glob(run + '/scratch/*.cpp') if h.lower() in os.path.basename(f).lower()
              and not re.search(r'_k\d+\.cpp$|_nopad\.cpp$', f)]
        if not fs: print(f'{rid} {h}: no file', flush=True); continue
        scored = [(qdiff(run, h, os.path.relpath(f, run)), f) for f in fs]
        best = min(((d[0], f) for d, f in scored))
        if best[0] == 0:
            print(f'{rid} {h}: IDENTICAL as is in {os.path.basename(best[1])}: {trypass(run, rid, h, best[1])}', flush=True); continue
        if best[0] > MAXD: print(f'{rid} {h}: best {best[0]} in {os.path.basename(best[1])}: skip', flush=True); continue
        try:
            out = subprocess.run([PY, '../c2trace/pads.py', h, os.path.relpath(best[1], run), '--write'], cwd=run,
                                 capture_output=True, text=True, timeout=1500).stdout
        except subprocess.TimeoutExpired:
            out = 'timeout'
        b = re.search(r'^best: .*$', out, re.M); ncls = len(re.findall(r'^c\d+ K=', out, re.M))
        w = re.search(r'best: K=(\d+) \((\d+) differ\)\s+-> (\S+)', out); res = ''
        if w and w.group(2) == '0' and w.group(1) != '0': res = ' TRY: ' + trypass(run, rid, h, os.path.join(run, w.group(3)))
        elif w and os.path.exists(os.path.join(run, w.group(3))) and int(w.group(2)) >= best[0]: os.remove(os.path.join(run, w.group(3)))
        print(f'{rid} {h}: before {best[0]} ({os.path.basename(best[1])}); {ncls} classes; {b.group(0) if b else out.strip().splitlines()[-1:] }{res}', flush=True)
