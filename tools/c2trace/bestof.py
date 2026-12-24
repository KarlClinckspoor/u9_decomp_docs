"""bestof.py HEX [scratch/FILE.cpp ..] [--write] : compares EVERY saved version of a function (all scratch/*HEX*.cpp by default) and names the closest one.
Run it from the run folder before you report a miss: the last version is often not the best (495C40 and 5012D0 had an identical or closer older one).
Identical version: prints the rows it still lacks (autorows.py). --write: copies the best to scratch/<HEX>_best.cpp (the behaviour check uses that file)."""
import sys, os, re, glob, shutil, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
def main():
    a = [x for x in sys.argv[1:] if x[:2] != '--']; hx = a[0].upper().lstrip('0'); fs = a[1:]
    if not fs: fs = sorted({f for h in (hx, hx.lower()) for f in glob.glob(f'scratch/*{h}*.cpp')}, key=os.path.getmtime)
    fs = [f for f in fs if not os.path.basename(f).startswith('_')]
    if not fs: sys.exit('no version of %s in scratch/' % hx)
    import respell as S; S.JOBS = 3; by = {}; R = []; seen = {}
    for f in fs:
        x = open(f, errors='replace').read()
        if x in seen: continue
        seen[x] = f; by.setdefault(tuple(S.Runner.flags(f)), []).append((f, x))
    for fl, v in by.items():
        r = S.Runner(hx, v[0][0])
        try: R += [(s[0] if s else 9999, -os.path.getmtime(f), f, s[2] if s else 0) for (f, _), s in zip(v, r.run([x for _, x in v]))]
        finally: r.close()
    R.sort()
    for n, _, f, tot in R[:12]: print('%-5s %s' % ('-' if n == 9999 else n, f + ('  (does not compile, or the function is not in it)' if n == 9999 else '')))
    n, _, f, tot = R[0]
    if n == 9999: return
    print('best of %d versions: %s, %d of %d differ (branches and exception map counted)' % (len(R), f, n, tot))
    if n == 0:
        o = subprocess.run([sys.executable, os.path.dirname(os.path.abspath(__file__)) + '/autorows.py', hx, f], capture_output=True, text=True).stdout.strip()
        print('IDENTICAL instructions. ' + ('Rows it lacks (add them to scratch/%s.tsv), then try.py:\n%s' % (hx, o) if o else 'No missing rows: run try.py'))
    if '--write' in sys.argv and os.path.basename(f) != f'{hx}_best.cpp':
        g = f'scratch/{hx}_best.cpp'; shutil.copy(f, g); print('copied to', g)
if __name__ == '__main__': main()
