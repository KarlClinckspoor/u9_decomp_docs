#!/usr/bin/env python3
"""retry_prep.py RID "HEX:priorrun:bestfile:count" ... -> prompt_<RID>_sonnet.md + run dir with scratch/prior/<HEX>/
(pilot 2026-12-16: near-miss retries). Needs a fresh match_eval_snapshot (make_snapshot.sh). Writes scratch/Rt_<RID>.h
(the run header cycle.py post looks for) and appends '<RID>\tRt_<RID>' to cycle_<batch>.tsv (batch = RID minus last letter)."""
import sys, os, re, glob, shutil, subprocess
ME = os.path.dirname(os.path.abspath(__file__)); U9E = os.path.dirname(ME); M = f"{U9E}/match"
rid, items = sys.argv[1], sys.argv[2:]
pool = {}
for l in subprocess.run(f"{U9E}/../../.venv/bin/python pool.py --tsv --top 100000 --max 100000", shell=True, cwd=M, capture_output=True, text=True).stdout.splitlines():
    r = l.split('\t')
    if l[:1] != '#' and len(r) >= 8: pool[r[0].upper()] = (int(r[1]), r[7])
run = subprocess.run(f"bash {ME}/make_run.sh {rid}_sonnet", shell=True, capture_output=True, text=True).stdout.strip().splitlines()[-1]
lines = []
for it in items:
    h, prior, best, cnt = it.split(':'); h = h.upper()
    src = f"{U9E}/match_eval_{prior}_sonnet"; dst = f"{run}/scratch/prior/{h}"; os.makedirs(dst)
    shutil.copy(f"{src}/{best}", dst)
    for t in glob.glob(f"{src}/scratch/{h}*.tsv")[:3] + glob.glob(f"{src}/scratch/*.h") + [f"{src}/scratch/REPORT.md", f"{src}/src/eval_stubs.cpp"]:
        if os.path.exists(t): shutil.copy(t, dst)
    sz, nm = pool[f"00{h}"]
    kc = nm.split('::')[0] if '::' in nm and os.path.exists(f"{M}/include/cls/{nm.split('::')[0]}.h") else ''
    lines.append((int(cnt), f"- 0x00{h}  {sz} B  {nm}  prior: {cnt} differences, best file prior/{h}/{os.path.basename(best)}"
                  + (f"  (known class: include/cls/{kc}.h)" if kc else '')))
lines.sort()
budget = 2 * len(lines) + 3
s = open(f"{ME}/prompt_retry.md").read()
for k, v in (('{RUNDIR}', run), ('{BUDGET}', str(budget)), ('{CLASS}', rid), ('{METHODS}', '\n'.join(x for _, x in lines))): s = s.replace(k, v)
open(f"{ME}/prompt_{rid}_sonnet.md", 'w').write(s)
open(f"{run}/BUDGET", 'w').write(f"{budget}\n")
open(f"{run}/scratch/Rt_{rid}.h", 'w').write(f"/* {rid}: near-miss retries; each function file includes its own R_<HEX>.h */\n#pragma once\n")
open(f"{ME}/cycle_{rid[:-1]}.tsv", 'a').write(f"{rid}\tRt_{rid}\n")
print(rid, len(lines), 'functions, budget', budget, run)
