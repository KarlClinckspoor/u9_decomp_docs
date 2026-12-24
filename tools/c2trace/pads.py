"""pads.py HEX scratch/FILE.cpp [--func NAME] [--range 0-1100] [--at LINE] [--write]
Run from the RUN folder (like quick.py). Finds the declaration-pad count that fixes an operand-order or [base+index] near-miss
without sweeping (rules 174-178):
  1. predictor/predict.py traces two compiles and splits K = 0..N added `typedef int` pads into classes (same class = same code);
  2. quick.py compiles one K per class and prints its differences.
Existing `typedef int zp..;`/`Tp..;` pad lines are removed first (K counts pads added to the file without them).
Pads go after the last top-level #include (or --at LINE). --func NAME: part of the mangled name when HEX is not in it
(also passed to quick.py as QFN). --write: write the best K as scratch/<FILE>_k<K>.cpp (a new file; the original stays).
About 10 s for the trace plus about 1 s per class.
"""
import os, re, sys, subprocess, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
PAD = re.compile(r'^\s*typedef\s+int\s+(zp|Tp|pad|zpad)\w*\s*;\s*$')

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('hex'); ap.add_argument('file')
    ap.add_argument('--func'); ap.add_argument('--range', default='0-1100'); ap.add_argument('--at', type=int)
    ap.add_argument('--write', action='store_true'); a = ap.parse_args()
    src = [l for l in open(a.file).read().split('\n') if not PAD.match(l)]
    at = a.at
    if not at:
        inc = [i for i, l in enumerate(src) if re.match(r'\s*#\s*include\b', l)]
        at = (inc[-1] + 2) if inc else (2 if src and 'vc5flags' in src[0] else 1)
    base = a.file[:-4] + '_nopad.cpp'; open(base, 'w').write('\n'.join(src))
    func = a.func or a.hex.lower().lstrip('0')
    try:
        p = subprocess.run([sys.executable, os.path.join(HERE, 'predictor', 'predict.py'), base, '--range', a.range,
                            '--at', str(at), '--func', func,
                            '--keep', os.path.join(os.path.abspath('.try'), 'pred', os.path.basename(base)[:-4])], capture_output=True, text=True, timeout=1200)
        out = p.stdout + p.stderr
        classes = re.findall(r'^class (c\d+): K = (.*?)\s+\(try K=(\d+)\)', out, re.M)
        if not classes:
            print(out[-3000:]); sys.exit('pads.py: the predictor gave no classes (see above)')
        print('\n'.join(l for l in out.split('\n') if l.startswith(('functions', 'class', 'no comparisons', 'file'))))
        env = dict(os.environ); env['QFN'] = a.func or env.get('QFN', '')
        if not env['QFN']: env.pop('QFN')
        best = None
        for name, ranges, k in classes:
            k = int(k); L = list(src); L[at - 1:at - 1] = ['typedef int zp%d;' % i for i in range(k)]
            f = a.file[:-4] + '_k%d.cpp' % k; open(f, 'w').write('\n'.join(L))
            q = subprocess.run([sys.executable, os.path.join(HERE, 'quick.py'), a.hex, f], capture_output=True, text=True,
                               env=dict(env, QNOAUTO='1'), timeout=600).stdout   # review T10: 1 compile per K, not 10
            m = re.search(r'(\d+) of (\d+) instructions differ', q); n = int(m.group(1)) if m else (0 if 'IDENTICAL' in q else 9999)
            print('%s K=%-5d (%s): %s' % (name, k, ranges, ('%d differ' % n) if n < 9999 else q.strip().split('\n')[-1][:120]))
            if best is None or n < best[0]: best = (n, k, f)
        for name, ranges, k in classes:          # keep only the best file, and only with --write
            f = a.file[:-4] + '_k%s.cpp' % k
            if os.path.exists(f) and not (a.write and best and f == best[2]): os.remove(f)
        print('best: K=%d (%d differ)%s' % (best[1], best[0], ('  -> ' + best[2]) if a.write else
              '   (rerun with --write to keep it; or put %d `typedef int zpN;` lines at line %d)' % (best[1], at)))
    finally:
        if os.path.exists(base): os.remove(base)

if __name__ == '__main__':
    main()
