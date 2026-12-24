#!/usr/bin/env python3
"""Build the candidate with VC5 SP3 + LINK 5.10 under wine, then byte-check vs u9.exe.

Usage: build.py [--nocheck] [-v] [src.cpp ...]   (default: all src/*.cpp)

Writes results.json (pass/fail per object) and regenerates PROGRESS.md and
docs/PROGRESS.md via progress.py. Toolchain/flags live in vc5.py.
For iterating on ONE function use try.py (incremental, ~2 s), not this.
"""
import collections, re, os, sys, glob, subprocess, json, time

import vc5

ROOT = vc5.ROOT


def parse_results(text):
    passed, failed = [], []
    for line in text.splitlines():
        if line.startswith("PASS "):
            name = line[5:].split(":")[0]
            passed.append(name[5:] if name.startswith("data ") else name)
        elif line.startswith("FAIL "):
            name = line[5:].split(":")[0].split(" @")[0]
            failed.append(name[5:] if name.startswith("data ") else name)
    return passed, failed


def main():
    args = [a for i, a in enumerate(sys.argv[1:]) if not a.startswith("-") and sys.argv[i] != "-j"]
    nocheck = "--nocheck" in sys.argv
    verbose = "-v" in sys.argv
    srcs = args or sorted(vc5.sources())
    import gate0
    bad = gate0.scan_all()
    if bad:
        print("GATE0 REJECT (LESSONS section 9; nothing compiled):\n  " + "\n  ".join(bad))
        return 1
    os.makedirs(os.path.join(ROOT, 'build', 'obj'), exist_ok=True)

    # incremental: skip a TU whose (source sha1, its flags, include/** + vc5.py hash) key matches the
    # last successful compile and whose .obj exists; --full recompiles everything
    import hashlib
    cpath = os.path.join(ROOT, 'build', 'obj', ".buildcache.json")
    cache = {} if "--full" in sys.argv or not os.path.exists(cpath) else json.load(open(cpath))
    objs, skipped, todo = [], 0, []
    jobs = int(sys.argv[sys.argv.index("-j") + 1]) if "-j" in sys.argv else max(1, min(4, (os.cpu_count() or 2) - 1))
    for src in srcs:
        rel = os.path.relpath(src, ROOT)
        obj = os.path.join("build", "obj", os.path.splitext(os.path.basename(src))[0] + ".obj")
        key = hashlib.sha1(open(src, "rb").read() + b"\0" + " ".join(vc5.flags_for(rel)).encode()
                           + b"\0" + vc5.dep_sha1(src).encode()).hexdigest()
        if cache.get(rel) == key and os.path.exists(os.path.join(ROOT, obj)):
            objs.append(obj); skipped += 1
            continue
        todo.append((src, rel, obj, key)); objs.append(obj)
    if todo:
        from concurrent.futures import ThreadPoolExecutor
        vc5.ensure_wineserver(); bad, n = [], 0
        with ThreadPoolExecutor(jobs) as ex:
            for (src, rel, obj, key), p in zip(todo, ex.map(lambda t: vc5.compile_one(t[1], t[2]), todo)):
                n += 1
                if p.returncode != 0:
                    cache.pop(rel, None); bad.append(rel); print(f"COMPILE FAIL {rel}\n{p.stdout}\n{p.stderr}")
                    continue
                cache[rel] = key
                out = "\n".join(l for l in p.stdout.splitlines() if l.strip() and l.strip() != os.path.basename(src))
                if out: print(out)
                if n % 500 == 0: print(f"  {n}/{len(todo)} compiled", flush=True); json.dump(cache, open(cpath, "w"))
        if bad:
            json.dump(cache, open(cpath, "w")); print(f"{len(bad)} file(s) do not compile")
            return 1

    json.dump(cache, open(cpath, "w"))
    if skipped:
        print(f"incremental: {skipped}/{len(srcs)} TUs unchanged, {len(srcs) - skipped} compiled")
    p = vc5.link(objs, "build/candidate.exe")
    if p.returncode != 0:
        print(f"LINK FAIL\n{p.stdout}\n{p.stderr}")
        return 1
    if p.stdout.strip():
        print(p.stdout.strip())
    # review Dec 15 F14/F20, WARN only: functions with no manifest row (dummies, unrowed helpers) and func rows
    # defined more than once (static copies); full list in gate_rows.txt
    try:
        rw = gate0.row_warnings()
        open(os.path.join(ROOT, 'build', 'gate_rows.txt'), "w").write("\n".join(rw) + "\n")
        if rw:
            k = collections.Counter(w.split()[0] for w in rw)
            print("gate0 rows (warning): " + ", ".join(f"{n} {t}" for t, n in sorted(k.items())) + " -> gate_rows.txt")
    except Exception as e:
        print(f"gate0 rows: check failed ({e})")

    if nocheck:
        return 0
    p = subprocess.run([sys.executable, "tools/mcheck.py", "build/candidate.exe", "config/manifest.tsv"] +
                       (["-v"] if verbose else []), cwd=ROOT, capture_output=True, text=True)
    print(p.stdout, end="")
    if p.stderr:
        print(p.stderr, end="")

    finished = p.returncode in (0, 1) and re.search(r"^=== \d+ passed, \d+ failed ===$", p.stdout, re.M) \
        and "Traceback" not in p.stderr
    if not finished:
        print("mcheck did not finish normally (crash or error above): results.json and progress pages NOT written")
        return 2
    if not args:   # only a full build defines the official state
        passed, failed = parse_results(p.stdout)
        res = dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), passed=len(passed),
                   failed=len(failed), total=len(passed) + len(failed),
                   pass_list=passed, fail_list=failed,
                   src_sha1={os.path.basename(s): vc5.file_sha1(s) for s in srcs},
                   manifest_sha1=vc5.file_sha1(os.path.join(ROOT, 'config', 'manifest.tsv')),
                   inputs_sha1=vc5.inputs_sha1())
        with open(os.path.join(ROOT, 'build', 'results.json'), "w") as f:
            json.dump(res, f, indent=1)
        q = subprocess.run([sys.executable, "tools/progress.py"], cwd=ROOT,
                           capture_output=True, text=True)
        print(q.stdout, end="")
        if q.returncode != 0:
            print(q.stderr, end="")
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
