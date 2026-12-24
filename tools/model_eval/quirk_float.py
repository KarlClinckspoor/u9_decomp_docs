# quirk_float.py (run from match/): re-try failed attempts whose source uses NAMED float globals
# (bss rows with float/double mangling) with the exact literal instead (LESSONS 14.12 follow-up).
import csv, glob, os, re, struct, subprocess, sys
sys.path.insert(0, '.')
import mcheck as m
secs = m.sections(m.ORIG)
U9E = os.path.abspath('..')
matched = {l.split('\t')[1].lower() for l in open('manifest.tsv') if l.startswith('func\t')}
matched |= {l.split('\t')[2].lower() for l in open('manifest.tsv') if l.startswith('func\t')}
best = {}
for log in glob.glob(f'{U9E}/match/attempts.csv') + glob.glob(f'{U9E}/model_eval/parked/*/attempts.csv'):
    base = os.path.dirname(log)
    for r in csv.DictReader(open(log)):
        fn = r['function']; va = fn[-8:].lower()
        if r['result'] != 'FAIL' or fn.lower() in matched or va in matched: continue
        try: sc = int(r['score'])
        except ValueError: continue
        p = os.path.join(base, r['file'])
        if not os.path.exists(p): continue
        if fn not in best or sc < best[fn][0]: best[fn] = (sc, p, fn)
lit = lambda v, dbl: (repr(v) if dbl else ('%.9g' % v)) 
n = 0
for fn, (sc, p, _) in sorted(best.items()):
    stem = p[:-4]
    tsv = next((t for t in (stem + '.tsv', re.sub(r'_\d+$', '', stem) + '.tsv') if os.path.exists(t)), None)
    if not tsv: continue
    rows = [l.rstrip('\n').split('\t') for l in open(tsv) if l.strip()]
    src = open(p).read(); keep = []
    def nm(c):
        mm = re.match(r'\?(\w+)@@', c) or re.match(r'_(\w+)$', c)
        return mm.group(1) if mm else None
    def ftype(c):
        n_ = nm(c)
        if not n_: return None
        if re.search(r'@@3M[AB]$', c): return 'f'
        if re.search(r'@@3N[AB]$', c): return 'd'
        mm = re.search(r'\b(float|double)\b[^;(){}]*\b' + n_ + r'\b\s*[;,=]', src)
        return mm and mm.group(1)[0]
    fl = [r for r in rows if r[0] == 'bss' and r[3] in ('4', '8') and ftype(r[4]) and '[' not in src.split(nm(r[4]))[1][:3]]
    if not fl: continue
    for r in rows:
        if r in fl:
            name = nm(r[4]); dbl = ftype(r[4]) == 'd'
            b = m.read_bytes(m.ORIG, secs, int(r[2], 16), 8 if dbl else 4)
            v = struct.unpack('<d' if dbl else '<f', b)[0]
            l = lit(v, dbl); l = l if ('.' in l or 'e' in l) else l + '.0'
            l = l + ('' if dbl else 'f')
            src = re.sub(r'^\s*(extern\s+("C"\s*)?)?(const\s+)?(float|double)\s+' + name + r'\s*(=[^;,]*)?;\s*$', '', src, flags=re.M)
            src = re.sub(r'extern\s+"C"\s*\{\s*(const\s+)?(float|double)\s+' + name + r'\s*;\s*\}', '', src)
            src = re.sub(r'(?<![\w.])' + name + r'\b', '(' + l + ')', src)
        else: keep.append(r)
    # leftover multi-name declarations like "float (0.0f), (1.0f);" -> drop
    src = re.sub(r'^\s*(extern\s+)?(const\s+)?(float|double)\s+(\([^)]*\)\s*(=[^;,]*)?,?\s*)+;\s*$', '', src, flags=re.M)
    out = f'scratch/qf/{fn}.cpp'; os.makedirs('scratch/qf', exist_ok=True)
    src = src.replace('#include "', '#include "' + os.path.relpath(os.path.dirname(p), 'scratch/qf') + '/', 1) if '#include "cls/' not in src and '#include "u9.h"' not in src else src
    open(out, 'w').write(src); open(out[:-4] + '.tsv', 'w').write(''.join('\t'.join(r) + '\n' for r in keep))
    res = subprocess.run([sys.executable, 'try.py', out, fn, '--rows', out[:-4] + '.tsv', '--quiet', '--note', 'quirk_float sweep'], capture_output=True, text=True).stdout
    v = [l for l in res.splitlines() if l.startswith(('PASS', 'FAIL', 'COMPILE', 'LINK')) or 'error' in l][:1]
    n += 1; print(f'{fn}: was {sc} ({os.path.relpath(p, U9E)}) -> {v[0][:90] if v else res.strip()[-120:]}', flush=True)
print(n, 'retried')
