# Group unmatched functions whose bytes are identical once address-like operands are masked.
import sys, subprocess, collections
sys.path.insert(0, '.')
import eh, mcheck
img = eh.Image(mcheck.ORIG)
rows = subprocess.run([sys.executable, 'pool.py', '--tsv', '--top', '100000', '--max', '2000'],
                      capture_output=True, text=True).stdout.splitlines()
fam = collections.defaultdict(list)
for r in rows:
    if r.startswith('#'): continue
    f = r.split('\t'); va = int(f[0], 16); size = int(f[1]); eh_flag = 'E' in f[6]
    if size < 24: continue
    b = bytearray(img.data[img.off(va):img.off(va) + size])
    i = 0
    while i < len(b) - 4:
        if b[i] in (0xE8, 0xE9):                      # call/jmp rel32
            b[i+1:i+5] = b'\0\0\0\0'; i += 5; continue
        v = int.from_bytes(b[i:i+4], 'little')
        if 0x400000 <= v < 0x1400000:                 # absolute address in the image
            b[i:i+4] = b'\0\0\0\0'; i += 4; continue
        i += 1
    fam[bytes(b)].append((va, size, eh_flag, f[7]))
groups = sorted((g for g in fam.values() if len(g) > 1), key=lambda g: -len(g) * g[0][1])
tot_fn = sum(len(g) for g in groups); tot_b = sum(len(g) * g[0][1] for g in groups)
print(f"{len(groups)} families, {tot_fn} functions, {tot_b:,} bytes (size >= 24, unmatched)")
for g in groups:
    print(f"{len(g):3d} x {g[0][1]:4d} B  EH={'y' if g[0][2] else 'n'}  {' '.join(hex(x[0]) for x in g[:4])}  {g[0][3][:40]}")
# Full member lists, one family per line: count, size, eh, head name, all VAs (first = head).
with open('../model_eval/families_full.tsv', 'w') as f:
    for g in groups:
        f.write(f"{len(g)}\t{g[0][1]}\t{'y' if g[0][2] else 'n'}\t{g[0][3]}\t{' '.join(f'{x[0]:X}' for x in g)}\n")
