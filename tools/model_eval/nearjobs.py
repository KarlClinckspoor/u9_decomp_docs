"""nearjobs.py: jobs(extra='') -> {HEX: (run folder, file)} : the best saved body of every open near miss (equiv_open.tsv, model_eval/misses, extra/<HEX>/scratch)"""
import csv, glob, os
ME = os.path.dirname(os.path.abspath(__file__)); U = os.path.dirname(ME)
def jobs_of(EXTRA=''):
    posted = {l.split('\t')[2].upper()[-6:] for l in open(U + '/match/manifest.tsv') if l.startswith('func\t')}
    jobs = {}
    if EXTRA:
        for h in os.listdir(EXTRA):
            if os.path.exists(f'{EXTRA}/{h}/scratch/{h}.cpp'): jobs[h.upper()] = (f'{EXTRA}/{h}', f'scratch/{h}.cpp')
    for r in csv.DictReader(open(ME + '/equiv_open.tsv'), delimiter='\t'):
        if os.path.exists(f"{U}/{r['run']}/{r['file']}"): jobs.setdefault(r['hex'].upper(), (f"{U}/{r['run']}", r['file']))
    runs = {}
    for f in glob.glob(U + '/match_eval_*_sonnet/scratch/*.cpp'): runs.setdefault(os.path.getsize(f), []).append(f)
    for f in glob.glob(ME + '/misses/*.cpp'):                       # the run folder the copy came from: its headers and rows are there
        b = open(f, 'rb').read(); src = [g for g in runs.get(len(b), []) if open(g, 'rb').read() == b]
        if src: g = max(src, key=os.path.getmtime); d = os.path.dirname(os.path.dirname(g)); jobs[os.path.basename(f)[:-4].upper()] = (d, os.path.relpath(g, d))
    return {h: v for h, v in jobs.items() if h not in posted}
