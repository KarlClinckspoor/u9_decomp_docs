# quirk_scan.py (run from match/): tag unmatched functions with the codegen patterns cracked so far.
#  wrap   : `fcom K; fstp [m]` (float-literal law, angle wrap loops)
#  fconst : reads float constants from memory (fld/fcomp/fsub/fmul ... DWORD/QWORD PTR ds:0x7...)
#  btest  : `test BYTE PTR [reg+off],imm` (byte alias in a union)
#  fptr   : by-value ElemSlot to a __fastcall pointer (push ecx; ... call [reg+off])  [rough]
# plus: class known (has a header in include/cls/ or a matched method of the same class prefix)
import sys, re, subprocess, collections, glob, os
sys.path.insert(0, '.')
import eh, mcheck
img = eh.Image(mcheck.ORIG)
rows = subprocess.run([sys.executable, 'pool.py', '--tsv', '--top', '100000', '--max', '4000'], capture_output=True, text=True).stdout.splitlines()
man = [l.split('\t') for l in open('manifest.tsv') if l.startswith('func\t')]
known_cls = {os.path.basename(p)[:-2] for p in glob.glob('include/cls/*.h')}
matched_cls = collections.Counter(re.split(r'::|_vf|_ctor|_dtor', n[1])[0] for n in man)
out = []
for r in rows:
    if r.startswith('#'): continue
    f = r.split('\t'); va = int(f[0], 16); size = int(f[1]); name = f[7]
    if size < 24 or 0x453000 <= va < 0x492000: continue
    ins = [t for a, b, t in img.disasm(va, size) if a < va + size]
    tags = []
    if any(t.startswith('fcom ') and 'ds:0x' in t and i + 1 < len(ins) and ins[i + 1].startswith('fstp') for i, t in enumerate(ins)): tags.append('wrap')
    nf = sum(1 for t in ins if re.match(r'f\w+\s+(DWORD|QWORD) PTR ds:0x7', t))
    if nf: tags.append(f'fconst{nf}')
    if any(re.match(r'test\s+BYTE PTR \[e\w\w\+0x', t) for t in ins): tags.append('btest')
    cls = name.split('::')[0] if '::' in name else ''
    if cls in known_cls: tags.append('cls-hdr')
    elif cls and matched_cls.get(cls, 0): tags.append(f'cls-m{matched_cls[cls]}')
    if tags: out.append((va, size, name, tags))
with open('../model_eval/quirk_candidates.tsv', 'w') as fo:
    for va, size, name, tags in sorted(out, key=lambda x: (-('wrap' in x[3]), -any(t.startswith('cls') for t in x[3]), x[1])):
        fo.write(f'{va:08X}\t{size}\t{name}\t{" ".join(tags)}\n')
c = collections.Counter(); b = collections.Counter()
for va, size, name, tags in out:
    for t in tags:
        k = re.sub(r'\d+$', '', t); c[k] += 1; b[k] += size
print({k: (c[k], b[k]) for k in c})
