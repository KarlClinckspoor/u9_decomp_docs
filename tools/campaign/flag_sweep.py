#!/usr/bin/env python3
"""flag_sweep.py [--max-score 60] [--flags /Oa,/Ow]: try compiler flags on every parked, still unmatched function.
Reads model_eval/parked/*_fail/NOTE.md like perm_parked.py. Bodies that clash with src/ (LNK2005: matched since) are cut
from the attempt first. --pod: instead of flags, remove the user copy ctors of plain-data structs (no dtor) and try once
(<fn>_pod.cpp + header copies; functions without such a struct are skipped). A PASS is kept as <parked dir>/<fn>_flag.cpp (first line `// vc5flags: ...`). 3 at a time."""
import concurrent.futures as cf, glob, os, re, subprocess, sys
ME = os.path.dirname(os.path.abspath(__file__)); M = os.path.join(os.path.dirname(ME), "match")
sys.path.insert(0, ME)
import cycle
opt = lambda n, d: sys.argv[sys.argv.index(n) + 1] if n in sys.argv else d
mx = float(opt("--max-score", "60")); pod = "--pod" in sys.argv; flags = [] if pod else opt("--flags", "/Oa,/Ow").split(",")
man = {l.split("\t")[2].upper() for l in open(f"{M}/manifest.tsv") if l.startswith("func\t")}
OUT = f"{M}/scratch/flagsweep"; os.makedirs(OUT, exist_ok=True)


def cut(txt, names):
    for m in reversed(list(cycle.DEFRE.finditer(txt))):
        if m.group(1) in names:
            i, d = m.end(), 1
            while i < len(txt) and d:
                d += {"{": 1, "}": -1}.get(txt[i], 0); i += 1
            txt = txt[:m.start()] + txt[i:]
    return txt


def trial(src, name, tsv, fl):
    cmd = [sys.executable, "try.py", src, name, "--rows", tsv, "--quiet", "--no-equiv", "--note", f"flag sweep {fl}"]
    p = subprocess.run(cmd + (["--flags", fl] if fl else []), cwd=M, capture_output=True, text=True, timeout=900)
    return p.stdout + p.stderr


def strip_copy(txt):
    """Remove `T(const T &o) ...` from every struct T that has no dtor; returns (text, names removed)."""
    gone = []
    for m in reversed(list(re.finditer(r"\b(\w+)\(const (\w+)\s*&\s*\w*\)\s*", txt))):
        n = m.group(1)
        if n != m.group(2) or "~" + n in txt or "lem" in n or "Slot" in n: continue
        i = m.end()
        if txt[i] == ":":
            i = txt.index("{", i)
        if txt[i] == ";":
            i += 1
        elif txt[i] == "{":
            i, d = i + 1, 1
            while d: d += {"{": 1, "}": -1}.get(txt[i], 0); i += 1
        else:
            continue
        txt = txt[:m.start()] + txt[i:]; gone.append(n)
    return txt, gone


def one(job):
    sc, fn, cpp, tsv, d = job
    name = next((r.split("\t")[1] for r in open(tsv) if r.startswith("func\t") and r.split("\t")[2].upper() == "00" + fn[6:].upper()), None)
    if not name:
        return fn, sc, "no func row"

    gone = []

    def inc(m):
        h = m.group(1).replace("cls/", "")
        if pod:
            hp = next((x for x in (f"{d}/{h}", f"{M}/include/cls/{h}") if os.path.exists(x)), None)
            if not hp: return m.group(0)
            t, g = strip_copy(open(hp).read())
            if not g: return f'#include "cls/{h}"' if hp.startswith(M) else f"typedef int zh_{re.sub(r'\W', '_', h)};\n" + t   # rule 196
            gone.extend(g); open(f"{OUT}/{fn}_{h}", "w").write(t); return f'#include "{fn}_{h}"'
        if os.path.exists(f"{M}/include/cls/{h}"): return f'#include "cls/{h}"'
        if not os.path.exists(f"{d}/{h}"): return m.group(0)
        # review T10 / rule 196: an opened header counts +1; pasting it drops that, so a typedef stands in for it
        return f"typedef int zh_{re.sub(r'\W', '_', h)};\n" + open(f"{d}/{h}").read()
    txt = re.sub(r'^#include "((?:cls/)?[^"/]+\.h)"', inc, open(cpp).read(), flags=re.M)
    if pod:
        txt, g = strip_copy(txt); gone += g
        if not gone: return fn, sc, "skipped: no plain-data copy ctor"
    src = f"{OUT}/{fn}.cpp"; res = {}
    for fl in [""] + flags:
        for _ in range(3):
            open(src, "w").write(txt)
            o = trial(src, name, tsv, fl)
            dup = set(re.findall(r'LNK2005: "[^"]*?((?:\w+::)+~?\w+)\(', o))
            new = cut(txt, dup) if dup else txt
            if new == txt: break
            txt = new
        m = re.search(r"^(PASS|FAIL) \S+ \(\d+ B\) score (\S+)", o, re.M)
        if not m:
            e = re.search(r"error \w+: .*", o)
            return fn, sc, "does not build: " + (e.group(0)[:110] if e else o.strip()[:80].replace("\n", " "))
        if m[1] == "PASS" and pod:
            open(f"{d}/{fn}_pod.cpp", "w").write(txt)
            for h in glob.glob(f"{OUT}/{fn}_*.h"): open(f"{d}/{os.path.basename(h)}", "w").write(open(h).read())
            return fn, sc, f"PASS without copy ctor of {','.join(gone)} -> {d}/{fn}_pod.cpp"
        if m[1] == "PASS":
            open(f"{d}/{fn}_flag.cpp", "w").write((f"// vc5flags: {fl}\n" if fl else "") + txt)
            return fn, sc, f"PASS with {fl or 'no flag'} -> {d}/{fn}_flag.cpp"
        res[fl or "base"] = m[2]
    return fn, sc, " ".join(f"{k}={v}" for k, v in res.items())


jobs, seen = [], set()
for note in sorted(glob.glob(f"{ME}/parked/*_fail/NOTE.md")):
    d = os.path.dirname(note)
    for l in open(note):
        f = l.rstrip("\n").split("\t")
        if len(f) != 3 or not re.fullmatch(r"fun_[0-9a-f]{8}", f[0]) or f[0] in seen: continue
        sc = float(f[1].split()[-1])
        if sc > mx or ("00" + f[0][6:]).upper() in man: continue
        cpp = os.path.join(d, os.path.basename(f[2]))
        tsv = next((t for t in (re.sub(r"\.cpp$", ".tsv", cpp), re.sub(r"(_\d+)?\.cpp$", ".tsv", cpp)) if os.path.exists(t)), None)
        if os.path.exists(cpp) and tsv: seen.add(f[0]); jobs.append((sc, f[0], cpp, tsv, d))
print(len(jobs), "functions", flush=True)
with cf.ThreadPoolExecutor(2 if pod else 3) as ex:
    for r in ex.map(one, sorted(jobs)): print(f"{r[0]} (parked {r[1]:g}): {r[2]}", flush=True)
