#!/usr/bin/env python3
"""promote_one.py <file.cpp> <rows.tsv> <hex VA> : promote one hand-fixed function (a *_flag.cpp, *_perm.cpp or *_lead.cpp
whose includes are already "cls/..."). Adds its rows, generates missing stubs, runs linkfix, checks with the link build.py
does; everything is undone if it does not PASS. Run build.py afterwards."""
import os, re, shutil, subprocess, sys
ME = os.path.dirname(os.path.abspath(__file__)); M = os.path.join(os.path.dirname(ME), "match")
f, tsv, hx = sys.argv[1], sys.argv[2], sys.argv[3].upper().lstrip("0")
txt = open(f).read(); fn = "FUN_00" + hx.lower()
base = f"cls_lead_{hx.lower()}"; src, stb = f"src/{base}.cpp", f"src/cls_stubs_{base[4:]}.cpp"
if os.path.exists(f"{M}/{src}"): sys.exit(f"{src} exists")
bak = {p: open(f"{M}/{p}").read() for p in ["manifest.tsv"] + ["src/" + x for x in os.listdir(f"{M}/src") if x.startswith("cls_")]}
L = bak["manifest.tsv"].splitlines(); have = {(c[0], c[4]) for c in (l.split("\t") for l in L) if len(c) > 4}
fva = {c[2].upper() for c in (l.split("\t") for l in L) if c[0] == "func"}
add = []
for l in open(tsv):
    c = l.rstrip("\n").split("\t")
    if len(c) < 5 or (c[0], c[4]) in have: continue
    if c[0] == "func" and (c[2].upper() != "00" + hx or c[2].upper() in fva): continue
    if c[0] == "func": c[1] = fn
    have.add((c[0], c[4])); add.append("\t".join(c))
mark = re.match(r"(// vc5flags:[^\n]*\n)?", txt).end()
open(f"{M}/{src}", "w").write(txt[:mark] + f"/* {fn.lower()} (promote_one) */\n" + txt[mark:])
open(f"{M}/manifest.tsv", "w").write("\n".join(L + add) + "\n")
incs = "".join(re.findall(r'^#include "cls/[^\n]*\n', txt, re.M))
env = dict(os.environ, U9_NO_AUTOSTUB="1")
tr = lambda: subprocess.run([sys.executable, "try.py", src, fn, *([] if os.environ.get("V") else ["--quiet"]), "--no-equiv"], cwd=M, capture_output=True, text=True, env=env).stdout
stubs = ""
for _ in range(6):
    o = tr()
    if re.search(r"^PASS", o, re.M): break
    if "LNK2005" in o:
        print(subprocess.run([sys.executable, f"{ME}/linkfix.py", src, "8"], cwd=M, capture_output=True, text=True).stdout.strip()[:400])
    new = ""
    for r, n, a, c in re.findall(r'unresolved external symbol "(?:public|protected|private): (?:virtual )?(?:static )?(?:(.*?) )?__thiscall ((?:\w+::)+~?\w+)\((.*?)\)( const)?"', o):
        s = f"{n}({'' if a == 'void' else a}){c}"
        if s not in stubs + new: new += f"{r + ' ' if r else ''}{s} {'{}' if r in ('', 'void') else '{ return 0; }'}\n"
    for r, cc, n, a in re.findall(r'unresolved external symbol "([\w ]+?[ *&]*) ?(__cdecl|__stdcall|__fastcall) (\w+)\((.*)\)" \(', o):
        if f" {n}(" not in stubs + new: new += f"{r} {cc} {n}({'' if a == 'void' else a}) {'{}' if r.strip() == 'void' else '{ return 0; }'}\n"
    for n, k in re.findall(r"unresolved external symbol __imp__(\w+)@(\d+)", o):   # Windows import
        if f"_imp__{n}(" not in stubs + new: new += f'extern "C" int __stdcall _imp__{n}({", ".join(["int"] * (int(k) // 4))}) {{ return 0; }}\n'
    if not new and "LNK2005" not in o: break
    if new:
        stubs += new; open(f"{M}/{stb}", "w").write(incs + stubs)
if re.search(r"^PASS", o, re.M):
    # review F17: linkfix may have edited other objects; the whole build must still hold
    pc = subprocess.run(f"{sys.executable} build.py >/dev/null 2>&1; {sys.executable} progress.py --check", shell=True, cwd=M,
                        capture_output=True, text=True)
    if pc.returncode != 0:
        print("PROMOTED but progress --check FAILED (another function lost?):", (pc.stdout + pc.stderr).strip()[-300:]); sys.exit(1)
    print("PROMOTED", re.search(r"^PASS.*", o, re.M)[0], f"(+{len(add)} rows); progress --check ok"); sys.exit(0)
for p, t in bak.items():
    if open(f"{M}/{p}").read() != t: open(f"{M}/{p}", "w").write(t)
for p in (src, stb):
    if os.path.exists(f"{M}/{p}"): os.remove(f"{M}/{p}")
print("UNDONE", fn, "|", " ".join(l for l in o.splitlines() if re.search("FAIL|error|LNK|mcheck", l) or os.environ.get("V"))[:1500]); sys.exit(1)
