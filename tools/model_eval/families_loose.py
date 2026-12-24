# Loose families: unmatched functions whose INSTRUCTION SKELETON is identical once every number
# (address, displacement, immediate) is masked. Strict families (families.py) are subsets.
# Members of one loose family can usually share one famgen template with FAMIMM constants;
# famgen --plan on the head lists what varies. Also tags families whose head size equals a
# promoted template's size (try that template first: no worker needed).
# Run from match/:  uv run python ../model_eval/families_loose.py  -> ../model_eval/families_loose.tsv
import sys, re, subprocess, collections
sys.path.insert(0, '.')
import eh, mcheck
img = eh.Image(mcheck.ORIG)
rows = subprocess.run([sys.executable, 'pool.py', '--tsv', '--top', '100000', '--max', '2000'],
                      capture_output=True, text=True).stdout.splitlines()
NUM = re.compile(r'0x[0-9a-f]+|\b\d+\b')
fam = collections.defaultdict(list)
for r in rows:
    if r.startswith('#'):
        continue
    f = r.split('\t'); va = int(f[0], 16); size = int(f[1])
    if size < 24:
        continue
    ins = [(b[0], len(b), NUM.sub('#', t)) for a, b, t in img.disasm(va, size) if a < va + size]
    fam[(size, tuple(ins))].append((va, f[7]))
groups = sorted((g for g in fam.values() if len(g) > 1), key=lambda g: -len(g) * 1)
out = []
for (size, _), g in sorted(fam.items(), key=lambda kv: -len(kv[1]) * kv[0][0]):
    if len(g) > 1:
        out.append(f"{len(g)}\t{size}\t{g[0][1]}\t{' '.join(f'{v:X}' for v, _ in g)}")
open('../model_eval/families_loose.tsv', 'w').write('\n'.join(out) + '\n')
tot = sum(int(l.split('\t')[0]) for l in out); tb = sum(int(l.split('\t')[0]) * int(l.split('\t')[1]) for l in out)
print(f"{len(out)} loose families, {tot} functions, {tb:,} bytes")
for l in out[:40]:
    c, s, n, v = l.split('\t')
    print(f"{c:>4} x {s:>4} B  {n[:44]:<44} {' '.join(v.split()[:3])}")
