#!/usr/bin/env python3
"""score_bundle.py <run_id>: from the run's attempts.csv only: try.py runs (distinct time+file,
famgen excluded), distinct functions that PASSed (head runs + famgen) and their bytes, per
template folder scratch/<HEX>/. Re-verification happens at promotion (famgen in match/)."""
import csv, os, sys, collections
U9E = os.environ.get('U9E') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
run = os.path.join(U9E, f"match_eval_{sys.argv[1]}")
rs = list(csv.DictReader(open(os.path.join(run, "attempts.csv"))))
man = {(r['time'], r['file']) for r in rs if not r['note'].startswith('famgen')}
passed = {}
fams = collections.defaultdict(set)
for r in rs:
    if r['result'] == 'PASS':
        passed[r['function']] = int(r['size'])
        key = r['note'][12:] if r['note'].startswith('famgen from') else r['file'].split('/')[1] if r['file'].count('/') > 1 else '?'
        fams[key.upper()].add(r['function'])
print(f"{sys.argv[1]}: try runs {len(man)}; PASS functions {len(passed)}, {sum(passed.values()):,} B")
for k, v in sorted(fams.items()):
    print(f"  {k}: {len(v)}")
