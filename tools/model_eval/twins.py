# twins.py (run from match/): unmatched functions whose instruction skeleton (numbers masked) equals
# a MATCHED function's -> candidates to instantiate from that function's source. -> ../model_eval/twins.tsv
import os
import sys, re, subprocess, collections
sys.path.insert(0, '.')
import eh, mcheck
from tumap import RASTERIZER_RANGE as R
img = eh.Image(mcheck.ORIG)
NUM = re.compile(r'0x[0-9a-f]+|\b\d+\b')
def skel(va, size):
    return tuple((b[0], len(b), NUM.sub('#', t)) for a, b, t in img.disasm(va, size) if a < va + size)
matched = {}
for l in open('manifest.tsv'):
    f = l.rstrip('\n').split('\t')
    if len(f) >= 5 and f[0] == 'func':
        va, size = int(f[2], 16), int(f[3])
        if size >= 10: matched.setdefault((size, skel(va, size)), []).append((va, f[1]))
rows = subprocess.run([sys.executable, 'pool.py', '--tsv', '--top', '100000', '--max', '4000'], capture_output=True, text=True).stdout.splitlines()
out = collections.defaultdict(list)
for r in rows:
    if r.startswith('#'): continue
    f = r.split('\t'); va = int(f[0], 16); size = int(f[1])
    if size < 10 or R[0] <= va < R[1]: continue
    k = (size, skel(va, size))
    if k in matched: out[matched[k][0]].append((va, size, f[7]))
_tw = '../model_eval/twins.tsv.%d' % os.getpid()        # review T10: write then rename, so a reader never sees half a file
with open(_tw, 'w') as fo:
    for (mva, mname), us in sorted(out.items(), key=lambda kv: -len(kv[1]) * kv[1][0][1]):
        fo.write(f"{mva:X}\t{mname}\t{us[0][1]}\t{len(us)}\t{' '.join(f'{v:X}' for v, _, _ in us)}\n")
os.replace(_tw, '../model_eval/twins.tsv')
print(len(out), 'matched heads with', sum(len(v) for v in out.values()), 'unmatched twins,', sum(s for v in out.values() for _, s, _ in v), 'B')
