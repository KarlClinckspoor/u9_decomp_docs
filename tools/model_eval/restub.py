#!/usr/bin/env python3
"""restub.py <RID>   (run from match/, after split_stubs.py): when the run's own src/eval_stubs.cpp needs no scratch header (N2i), ship it
unchanged as src/cls_stubs_<RID>.cpp and keep only the promotion's generated lines in the per-header files. Prints 'restub: no' and
changes nothing when the file includes headers."""
import glob, os, re, sys
rid = sys.argv[1]; E = open(f'../match_eval_{rid}_sonnet/src/eval_stubs.cpp', errors='replace').read()
if re.search(r'^\s*#\s*include', E, re.M) or not E.strip(): print('restub: no (includes headers or empty)'); raise SystemExit
have = {re.sub(r'\s+', ' ', l).strip() for l in E.split('\n') if l.strip()}
n = 0; gen = []
for f in [f'src/cls_stubs_{rid}.cpp'] + sorted(glob.glob(f'src/cls_stubs_{rid}_*.cpp')):
    if not os.path.exists(f): continue
    L = [l for l in open(f).read().split('\n') if l.strip()]
    keep = [l for l in L if re.match(r'\s*(#|/\*|//)', l) or re.sub(r'\s+', ' ', l).strip() not in have]
    code = [l for l in keep if not re.match(r'\s*(#|/\*|//)', l) and not re.fullmatch(r'\s*(?:(?:struct|class|union)\s+\w+\s*;\s*)+', l)]
    n += len(L) - len(keep)
    if f == f'src/cls_stubs_{rid}.cpp': gen = code; continue
    if code: open(f, 'w').write('\n'.join(keep) + '\n')
    else: os.remove(f)
open(f'src/cls_stubs_{rid}.cpp', 'w').write(E.rstrip('\n') + '\n' + ''.join(l + '\n' for l in gen))
print(f'restub: kept eval_stubs.cpp as is, {n} copied line(s) removed from the split files, {len(gen)} generated line(s) stay in the base file')
