#!/usr/bin/env python3
"""perm_parked.py: run perm.py on every near-miss FAIL a worker batch parked.

Usage: perm_parked.py PARKED_DIR [PARKED_DIR ...] [--max-score 10] [--max 60]

A PARKED_DIR is a model_eval/parked/<run>_fail folder written by cycle.py post: NOTE.md lines
`fun_xxxxxxxx<TAB>best score S<TAB>scratch/F.cpp`, plus F.cpp, its rows F.tsv and the class header.
For each function with 0 < S <= --max-score that is still unmatched and has its .tsv: the attempt
file's `#include "X.h"` becomes `#include "cls/X.h"` when the class was promoted (else the parked
header is inlined), the copy goes to scratch/permp/<fn>.cpp and perm.py searches it as an extra TU
with the .tsv rows. A PASS is copied to PARKED_DIR/<fn>_perm.cpp and printed as `PERM PASS`;
promote it by hand (the function stays parked). Lower score = closer (0 = byte match).
Attempts go through try.py and are logged in attempts.csv like any other.
"""
import os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def opt(name, default):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default


def main():
    max_score = float(opt("--max-score", "10")); budget = opt("--max", "60")
    a = sys.argv[1:]
    dirs = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] not in ("--max-score", "--max"))]
    if not dirs:
        print(__doc__); return 2
    man = {l.split("\t")[2].upper() for l in open(os.path.join(HERE, "manifest.tsv")) if l.startswith("func\t")}
    out = os.path.join(HERE, "scratch", "permp"); os.makedirs(out, exist_ok=True)
    npass = ntried = 0
    pdir = os.path.join(HERE, ".perm", f"run_{os.getpid()}")          # parallel perm_parked runs do not collide
    env = dict(os.environ, U9_PERMDIR=pdir)
    for d in dirs:
        note = os.path.join(d, "NOTE.md")
        if not os.path.exists(note):
            continue
        for l in open(note):
            f = l.rstrip("\n").split("\t")
            if len(f) != 3 or not re.fullmatch(r"fun_[0-9a-f]{8}", f[0]):
                continue
            fn, sc = f[0], float(f[1].split()[-1])
            if not 0 < sc <= max_score or ("00" + fn[6:]).upper() in man:
                continue
            cpp = os.path.join(d, os.path.basename(f[2]))
            tsv = next((t for t in (re.sub(r"\.cpp$", ".tsv", cpp), re.sub(r"(_\d+)?\.cpp$", ".tsv", cpp))
                        if os.path.exists(t)), None)
            if not os.path.exists(cpp) or not tsv:
                print(f"{fn}: no .cpp/.tsv in {d}, skipped"); continue
            name = next((r.split("\t")[1] for r in open(tsv) if r.startswith("func\t")
                         and r.split("\t")[2].upper() == ("00" + fn[6:]).upper()), None)
            if not name:
                print(f"{fn}: no func row in {tsv}, skipped"); continue

            def inc(m):
                h = m.group(1)
                if os.path.exists(os.path.join(HERE, "include", "cls", h)):
                    return f'#include "cls/{h}"'
                if os.path.exists(os.path.join(d, h)):
                    return open(os.path.join(d, h)).read()
                return m.group(0)
            base = re.sub(r'^#include "([^"/]+\.h)"', inc, open(cpp).read(), flags=re.M)
            src = os.path.join(out, f"{fn}.cpp")
            open(src, "w").write(base)
            ntried += 1
            p = subprocess.run([sys.executable, "perm.py", os.path.relpath(src, HERE), name,
                                "--rows", os.path.abspath(tsv), "--max", budget],
                               cwd=HERE, capture_output=True, text=True, timeout=7200, env=env)
            lines = p.stdout.splitlines()
            if p.returncode == 0:
                dst = os.path.join(d, f"{fn}_perm.cpp")
                shutil.copy(os.path.join(pdir, "pass.cpp"), dst)
                npass += 1
                print(f"PERM PASS {fn} (was {sc:g}): {next((x for x in lines if ': PASS' in x), '')} -> {dst}", flush=True)
            elif p.returncode == 3:
                print(f"{fn} (score {sc:g}): baseline does not compile/link here, no search")
            else:
                best = next((x for x in lines if x.startswith("best:")), "no scored variant")
                summ = next((x for x in lines if " attempts: " in x), "").strip()
                print(f"{fn} (score {sc:g}): {summ}; {best}", flush=True)
    print(f"perm_parked: {npass} PASS of {ntried} searched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
