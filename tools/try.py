#!/usr/bin/env python3
"""Fast single-attempt loop: compile ONE file, link, check + diff its functions.

Usage:
  try.py src/process_reg.cpp                      check every manifest function in that TU
  try.py src/process_reg.cpp 5dd6b0 5dd720        check only these (name substring / VA)
  try.py scratch/v7.cpp --as src/process_reg.cpp  try a variant IN PLACE OF a src file
  try.py scratch/new.cpp                          extra TU (new functions; must not
                                                  redefine symbols of src/)
Options:
  --flags "/Og- /Oa"   extra cl flags for the tried file only (after per-file flags)
  --note "text"        free text stored in attempts.csv (what you changed)
  --rows extra.tsv     extra manifest rows for this attempt only (e.g. bss rows
                       for named globals a variant defines); same TSV format
  --all                after the target, run the full mcheck (regression guard)
  --quiet              no diff output, just PASS/FAIL + score
  --no-equiv           skip the I/O equivalence check (equiv.py) after a FAIL

Gate 0 (before compiling): rejects _emit, __declspec(naked) and __asm outside a small
inline/static helper (LESSONS section 9). After a FAIL, equiv.py runs on the failed
functions: DIFF = the C means something else (hint follows), EQUIV = only codegen
shape differs, UNTESTED = inputs could not exercise enough of it.

Separate build dir (build/try/): never touches obj/ or candidate.exe, so it can run
while build.py runs. Other TUs are compiled incrementally into build/try/obj (only
when their source, a header or vc5.py changed). Every checked function is
appended to attempts.csv:
  time, file, as, function, size, result, score, insns_orig, insns_cand, flags, sha1, note
Exit code 0 only if every checked function PASSes.
"""
import os, sys, glob, io, csv, time, contextlib, subprocess

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import vc5, mcheck, diff, ver  # noqa: E402
from gate0 import gate0_tree  # noqa: E402

TRY = ver.build('try')
OBJ = os.path.join(TRY, "obj")                       # shared incremental objs of the other TUs
RUN = os.path.join(TRY, f"run_{os.getpid()}")        # this process only: tried.obj, cand.exe/.map, stubs
EXE = os.path.join(RUN, "cand.exe")
LOG = ver.build('attempts.csv')
LOG_HEAD = ["time", "file", "as", "function", "size", "result", "score",
            "insns_orig", "insns_cand", "flags", "sha1", "note"]


def opt(name, default=None):
    if name in sys.argv:
        i = sys.argv.index(name)
        v = sys.argv[i + 1]
        del sys.argv[i:i + 2]
        return v
    return default


def run_equiv(names, rows_file):
    """I/O check of failed functions against the .try build; one line each."""
    cmd = [sys.executable, os.path.join(HERE, "tools", "equiv.py"), "--try", "--seeds", "32", "--json"]
    if rows_file:
        cmd += ["--rows", rows_file]
    t0 = time.time()
    p = subprocess.run(cmd + names, cwd=HERE, capture_output=True, text=True,
                       env=dict(os.environ, U9_TRYDIR=RUN))
    import json
    seen = False
    for ln in p.stdout.splitlines():
        if not ln.startswith("{"):
            continue
        r, seen = json.loads(ln), True
        v = r.get("verdict")
        if v == "DIFF":
            print(f"   equiv: DIFF {r['name']} - the C means something else: {r.get('why', '')}")
            for h in (r.get("hint") or [])[:3]:
                print(f"          {h}")
        elif v == "EQUIV":
            print(f"   equiv: EQUIV {r['name']} (cov {r['coverage']:.0%}) - same behaviour, only "
                  f"codegen shape differs: change form, not logic")
        elif v == "UNTESTED":
            print(f"   equiv: UNTESTED {r['name']} - {r.get('why', '')}")
        else:
            print(f"   equiv: {v} {r['name']} {r.get('why', '')}")
    if not seen:
        print("   equiv: no result (" + (p.stderr.strip().splitlines() or ["?"])[-1][:120] + ")")
    print(f"   (equiv {time.time() - t0:.0f} s; a test, not a proof; never counts as a match)")


import re  # noqa: E402  (main() imports it locally too)
SCALAR = re.compile(r'^(?:(?:unsigned|signed|const)\s+)*(?:void|char|short|int|long|float|double|bool|__int64)$')
def _stub_body(ret):
    """Body for an auto-stub returning RET: void/ctor {}, scalar or pointer 0, reference or struct by value through a
    null pointer (never runs; it only has to compile: A9e V3::operator=, A9a/A9g struct and reference returns)."""
    ret = (ret or "").strip()
    if not ret or ret == "void": return "{}"
    if ret.endswith("*") or SCALAR.match(ret): return "{ return 0; }"
    if ret.endswith("&"): return "{ return *(%s *)0; }" % ret[:-1].strip()
    return "{ return *(%s *)0; }" % ret

_BUILT = None
def from_build(src, obj):
    """take the object of the last build.py run if it was made from exactly this source, these headers and options"""
    global _BUILT
    import hashlib, json, shutil
    c = os.path.join(HERE, "build", "obj", ".buildcache.json"); b = ver.obj(src)
    if _BUILT is None: _BUILT = json.load(open(c)) if os.path.exists(c) else {}
    rel = os.path.relpath(src, HERE); fl = vc5.flags_for(rel)
    if ver.V != ver.BASE and ver.depends(src): rel = f"{ver.V}:{rel}"
    if rel not in _BUILT or not os.path.exists(b): return False
    k = hashlib.sha1(open(src, "rb").read() + b"\0" + " ".join(fl).encode() + b"\0" + vc5.dep_sha1(src).encode()).hexdigest()
    if k != _BUILT[rel]: return False
    t = obj + f".{os.getpid()}"; shutil.copyfile(b, t); os.replace(t, obj); return True


def compile_to(src, obj, extra=None, force=False):
    stamp = max(vc5.dep_stamp(src), os.path.getmtime(src),
                os.path.getmtime(os.path.join(HERE, "tools", "vc5.py")))
    if not force and os.path.exists(obj) and os.path.getmtime(obj) >= stamp:
        return None
    if not force and extra is None and from_build(src, obj): return None
    tmp = obj[:-4] + f".{os.getpid()}.obj"             # never expose a half-written shared obj
    p = vc5.compile_one(os.path.relpath(src, HERE), os.path.relpath(tmp, HERE), extra)
    if p.returncode != 0 or not os.path.exists(tmp):
        if os.path.exists(tmp):
            os.remove(tmp)
        return p.stdout + p.stderr
    os.replace(tmp, obj)
    return None


def publish():
    """Copy this run's outputs to build/try/ (cand.exe, cand.map, tried.obj) for diff.py & co."""
    import shutil
    for n in ("cand.exe", "cand.map", "tried.obj"):
        src = os.path.join(RUN, n)
        if os.path.exists(src):
            tmp = os.path.join(TRY, f"{n}.{os.getpid()}")
            shutil.copy(src, tmp)
            os.replace(tmp, os.path.join(TRY, n))


def defined_symbols(obj):
    out = subprocess.run(["objdump", "-t", obj], capture_output=True, text=True).stdout
    syms = set()
    for line in out.splitlines():
        # (sec  N) with N>0 = defined here; skip undefined (sec 0) and statics labels
        if "(sec  0)" in line or "(sec -" in line:
            continue
        parts = line.split()
        if parts and ("(scl   2)" in line or ("(scl   3)" in line and parts[-1].startswith("_$E"))):
            syms.add(parts[-1])                      # _$E<n>: static dynamic initialisers (A4e, A8k)
    return syms


def log_attempt(entries):
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(LOG_HEAD)
        for e in entries:
            w.writerow([e.get(k, "") for k in LOG_HEAD])


def main():
    flags = (opt("--flags") or "").split()
    note = opt("--note", "")
    as_src = opt("--as")
    extra_rows = opt("--rows")
    if extra_rows:
        diff.EXTRA_ROWS.append(os.path.abspath(extra_rows))
    full = "--all" in sys.argv
    no_equiv = "--no-equiv" in sys.argv
    quiet = "--quiet" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    tried = os.path.abspath(args[0])
    wanted = args[1:]
    if not os.path.exists(tried):
        raise SystemExit(f"no such file: {args[0]}")
    srcs = sorted(vc5.sources())
    replaced = os.path.abspath(as_src) if as_src else (tried if tried in srcs else None)
    if as_src and replaced not in srcs:
        raise SystemExit(f"--as {as_src}: not a file in src/")
    bad = gate0_tree(tried)
    if bad:
        print(f"GATE0 REJECT {args[0]} (LESSONS section 9; not compiled)\n  " + "\n  ".join(bad))
        log_attempt([dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), file=args[0],
                          **{"as": as_src or ""}, function="*", result="GATE0_REJECT",
                          flags=" ".join(flags), sha1=vc5.file_sha1(tried), note=note)])
        return 1
    os.makedirs(OBJ, exist_ok=True)
    os.makedirs(RUN, exist_ok=True)
    import atexit, shutil
    atexit.register(shutil.rmtree, RUN, True)
    t0 = time.time()

    # 2. the tried file, always recompiled (flags may differ), with the flags of the
    #    file it replaces
    os.environ["U9_TRIED"] = os.path.splitext(os.path.basename(replaced or tried))[0]   # whose _$E rows are its own
    flag_src = tried if (replaced and vc5._marker_flags(tried)) else (replaced or tried)   # review F8: own marker wins
    tobj = os.path.join(RUN, "tried.obj")
    if os.path.exists(tobj):
        os.remove(tobj)
    p = vc5.run(["wine", vc5.CL, "/c", "/nologo"] + vc5.flags_for(flag_src, flags) + ([] if ver.depends(flag_src) else ver.flags(tried)) +
                ["/Iinclude", os.path.relpath(tried, HERE), "/Fo" + os.path.relpath(tobj, HERE)])
    if p.returncode != 0 or not os.path.exists(tobj):
        msg = (p.stdout + p.stderr).strip()
        print(f"COMPILE FAIL {args[0]}\n{msg}")
        if "C1001" in msg:
            print("(VC5 internal compiler error: the whole TU produced no .obj. "
                  "See LESSONS ICE law; isolate the variant in its own file.)")
        log_attempt([dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), file=args[0],
                          **{"as": as_src or ""}, function="*", result="COMPILE_FAIL",
                          flags=" ".join(flags), sha1=vc5.file_sha1(tried), note=note)])
        return 1
    tsyms = defined_symbols(tobj)

    # 1. other TUs, incremental
    objs = []
    import re
    tdefs = set(re.findall(r"(\b\w+::~?\w+)\s*\([^;{)]*\)\s*(?:const\s*)?(?::[^;{]*)?\{", open(tried).read()))
    for s in srcs:
        if s == replaced:
            continue
        o = os.path.join(OBJ, os.path.basename(s)[:-4] + ".obj")
        bn = os.path.basename(s)
        if (bn == "eval_stubs.cpp" or bn.startswith("stub_")) and tdefs and not os.environ.get("U9_NO_AUTOSTUB"):
            # stubs of methods the tried file defines would clash (LNK2005): compile a copy without them
            keep, gone = [], []
            # only stubs whose symbol the tried file really defines (2026-12-21, S9f: name-only filtering dropped
            # int s02(int) for a void s02(int), and vs26() for vs26(EvS), which other TUs still need)
            both = None if compile_to(s, o) else (defined_symbols(o) & tsyms)
            def clashes(qn):
                if both is None or "operator" in qn: return True       # no obj to compare: old name-only rule
                *cl, m = qn.split("::")
                pre = ("??0" if m == cl[-1] else "??1" if m.startswith("~") else f"?{m}") + \
                      ("@" if m == cl[-1] or m.startswith("~") else "@") + "@".join(reversed(cl)) + "@@"
                pre = pre.replace("??0@", "??0").replace("??1@", "??1")
                return any(x.startswith(pre) for x in both)
            for l in open(s).read().splitlines(True):
                m = re.search(r"(\b\w+::~?\w+)\s*\(", l)
                if m and m.group(1) in tdefs and "{" in l and l.rstrip().endswith("}") and clashes(m.group(1)):
                    gone.append(m.group(1)); continue
                keep.append(l)
            if gone:
                s = os.path.join(TRY, f"{bn[:-4]}.{os.getpid()}.cpp")   # same depth as src/: ../scratch includes resolve
                atexit.register(lambda f=s: os.path.exists(f) and os.remove(f))
                if not os.path.exists(s) or open(s).read() != "".join(keep):
                    open(s, "w").write("".join(keep))
                o = os.path.join(RUN, f"{bn[:-4]}_filtered.obj")
                print(f"  {bn[:-4]}: skipped {len(gone)} stub(s) the tried file defines: {', '.join(gone)[:200]}")
        err = compile_to(s, o)
        if err and os.path.exists(ver.obj(s)):      # someone else is editing it: the object of the last build does
            print(f"  note: {os.path.relpath(s, HERE)} does not compile at the moment, its last built object is used"); o, err = ver.obj(s), None
        if err:
            print(f"COMPILE FAIL {os.path.relpath(s, HERE)} (not the tried file)\n{err}")
            log_attempt([dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), file=args[0],
                              **{"as": as_src or ""}, function="*", result="COMPILE_FAIL_OTHER",
                              flags=" ".join(flags), sha1=vc5.file_sha1(tried), note=note)])
            return 1
        objs.append(o)
    objs.append(tobj)          # compiled first (step 2 above step 1), linked last
    # 3. link
    p = vc5.link([os.path.relpath(o, HERE) for o in objs], os.path.relpath(EXE, HERE))
    es = os.path.join(TRY, f"eval_stubs.{os.getpid()}.cpp")      # the copy step 1 filtered, if it did
    if not os.path.exists(es):
        es = os.path.join(HERE, "stubs", "eval_stubs.cpp")
    for _ in range(3):
        # eval_stubs.cpp redefines something another TU already has (LNK2005): drop those lines, relink
        if p.returncode == 0 or not os.path.exists(es) or os.environ.get("U9_NO_AUTOSTUB"):
            break
        dup = set()
        for m in re.finditer(r'^(\S+?\.obj) : error LNK2005: "(.*?)" \(\S+\) already defined in (\S+?\.obj)',
                             p.stdout + p.stderr, re.M):
            if "eval_stubs" in m.group(1) + m.group(3):
                d = m.group(2)
                n = re.search(r"((?:\w+::)*~?\w+)\s*\(", d) or re.search(r"(\w+)\s*(?:\[\d*\])?$", d)
                if n:
                    dup.add(n.group(1))
        if not dup:
            break
        keep, gone = [], []
        for l in open(es).read().splitlines(True):
            st = l.strip()
            hit = next((q for q in dup if not st.startswith(("extern", "#", "//")) and
                        (re.search(r"(?<![\w:])" + re.escape(q) + r"\s*\(", l) and st.endswith("}") or
                         "::" not in q and re.search(r"(?<![\w:])" + re.escape(q) + r"\s*(?:\[[^\]]*\])?\s*(?:=[^;]*)?;", l)
                         and "(" not in l.split(q)[0])), None)
            if hit:
                gone.append(hit); continue
            keep.append(l)
        if not gone:
            break
        fsrc = os.path.join(TRY, f"eval_stubs.dup.{os.getpid()}.cpp")
        atexit.register(lambda f=fsrc: os.path.exists(f) and os.remove(f))
        open(fsrc, "w").write("".join(keep))
        fobj = os.path.join(RUN, "eval_stubs_filtered.obj")   # equiv.py knows this name
        if compile_to(fsrc, fobj, force=True) is not None:
            break
        objs = [o for o in objs if "eval_stubs" not in os.path.basename(o)] + [fobj]
        es = fsrc                                # a second round drops more from this copy
        print(f"  eval_stubs: dropped {len(gone)} definition(s) another src/ file already has: "
              f"{', '.join(sorted(set(gone)))[:200]} (delete them from src/eval_stubs.cpp)")
        p = vc5.link([os.path.relpath(o, HERE) for o in objs], os.path.relpath(EXE, HERE))
    if p.returncode != 0:
        # unresolved member functions (vtable slots, callees): empty stubs in build/try/auto_stubs.cpp, relink once
        dem = re.findall(r'unresolved external symbol "(?:public|protected|private): (?:virtual )?(?:static )?(?:(.*?) )?__thiscall ((?:\w+::)+(?:~?\w+|operator\S+?))\((.*?)\)( const)?"',
                         p.stdout + p.stderr)
        free = [f for f in re.findall(r'unresolved external symbol "((?:unsigned |signed |const )*(?:struct |class |union )?\w+(?: const)?(?: ?[*&])*) (__cdecl|__stdcall|__fastcall) (\w+)\((.*?)\)"',
                                      p.stdout + p.stderr) if "::" not in f[2]]
        if (dem or free) and not os.environ.get("U9_NO_AUTOSTUB"):   # promote_class sets it: build.py has no auto-stubs
            inc = [os.path.abspath(os.path.join(os.path.dirname(tried), m))
                   for m in re.findall(r'^\s*#include\s+"([^"]+)"', open(tried).read(), re.M)]
            body = "".join(f'#include "{i}"\n' for i in inc if os.path.exists(i))
            for ret, name, a, c in dem:
                a = "" if a == "void" else a
                rb = _stub_body(ret)
                body += f'{(ret + " ") if ret else ""}{name}({a}){c or ""} {rb}\n'
            for ret, cc, name, a in free:       # free functions with a scalar/pointer/void result
                a = "" if a == "void" else a
                body += f'{ret} {cc} {name}({a}) {_stub_body(ret)}\n'
            asrc, aobj = os.path.join(RUN, "auto_stubs.cpp"), os.path.join(RUN, "auto_stubs.obj")
            open(asrc, "w").write(body)
            if free and compile_to(asrc, aobj, force=True) is not None:
                body = body[:body.index(f'{free[0][0]} {free[0][1]} {free[0][2]}(')]   # members only
                free = []
                open(asrc, "w").write(body)
            if os.environ.get("U9_KEEP_STUBS"):     # auto_twin.py promotes these stubs with the twin
                open(os.environ["U9_KEEP_STUBS"], "w").write(body)
            if compile_to(asrc, aobj, force=True) is None:
                print(f"  auto-stubbed {len(dem) + len(free)} unresolved function(s): "
                      f"{', '.join([d[1] for d in dem] + [f[2] for f in free])[:200]}")
                objs.append(aobj)
                p = vc5.link([os.path.relpath(o, HERE) for o in objs], os.path.relpath(EXE, HERE))
    if p.returncode != 0:
        print(f"LINK FAIL\n{p.stdout}\n{p.stderr}")
        log_attempt([dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), file=args[0],
                          **{"as": as_src or ""}, function="*", result="LINK_FAIL",
                          flags=" ".join(flags), sha1=vc5.file_sha1(tried), note=note)])
        return 1

    publish()
    # 4. which functions to check
    rows = diff.load(EXE)
    funcs = [r for r in rows if r["kind"] == "func" and "cand_va" in r]
    if wanted:
        sel = [diff.find_row(rows, w) for w in wanted]
    else:
        syms = defined_symbols(tobj)
        stem = os.environ["U9_TRIED"]
        def own_init(c):                     # _$E1@<file>: this file's dynamic initialiser (A4e, A8k)
            b, _, f = c.partition("@")
            return b.startswith("_$E") and b in syms and f in ("", stem)
        sel = [r for r in funcs if r["cand"] in syms or "_" + r["cand"] in syms or own_init(r["cand"])]
        if not sel:
            log_attempt([dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), file=args[0],
                              **{"as": as_src or ""}, function="*", result="NO_FUNCTION",
                              flags=" ".join(flags), sha1=vc5.file_sha1(tried), note=note)])
            print("no manifest function is defined in this file; name one explicitly "
                  "or add a manifest row (kind name va size cand_sym)")
    osecs, nsecs = mcheck.sections(mcheck.ORIG), mcheck.sections(EXE)
    ores = mcheck.Resolver([(r["va"], r["size"], i, r["kind"]) for i, r in enumerate(rows)])
    nres = mcheck.Resolver([(r.get("cand_va", -1), r["size"], i, r["kind"])
                            for i, r in enumerate(rows)])
    entries, allok = [], True
    mcheck.SWEEP = len(sel) > 40        # review 2026-12-22: per-function objdump unless a big combined file is checked
    for r in sel:
        oins = mcheck.disasm(mcheck.ORIG, r["va"], r["va"] + r["size"])
        nins = mcheck.disasm(EXE, r["cand_va"], r["cand_va"] + r["size"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ok = mcheck.compare_func(r, oins, nins, ores, nres, osecs, nsecs, EXE, rows, False)
        score, pairs, oi, ni, on, nn = diff.diff_row(r, EXE, rows)
        allok &= ok
        tag = "PASS" if ok else "FAIL"
        print(f"{tag} {r['name']} ({r['size']} B) score {score} "
              f"[{diff.summary(pairs) or 'identical'}]")
        if not ok:
            first = buf.getvalue().strip().splitlines()
            if first:
                print("   mcheck: " + first[0][5:])
            if not quiet:
                print(diff.render(r, score, pairs, oi, ni, on, nn,
                                  color=sys.stdout.isatty()))
        entries.append(dict(time=time.strftime("%Y-%m-%dT%H:%M:%S"), file=args[0],
                            **{"as": as_src or ""}, function=r["name"], size=r["size"],
                            result=tag, score=score, insns_orig=len(oi), insns_cand=len(ni),
                            flags=" ".join(flags), sha1=vc5.file_sha1(tried), note=note))
    log_attempt(entries)
    print(f"({time.time() - t0:.1f} s; logged {len(entries)} row(s) to attempts.csv)")
    failed = [e["function"] for e in entries if e["result"] == "FAIL"]
    if failed and not no_equiv and ver.V == ver.BASE:      # equiv.py knows 1.19f only
        run_equiv(failed, os.path.abspath(extra_rows) if extra_rows else None)

    if full:
        man = ver.MANIFEST
        if diff.EXTRA_ROWS:
            man = os.path.join(RUN, "manifest_merged.tsv")
            with open(man, "w") as f:
                for src_m in [ver.MANIFEST] + diff.EXTRA_ROWS:
                    f.write(open(src_m).read().rstrip("\n") + "\n")
        p = subprocess.run([sys.executable, "tools/mcheck.py", EXE, man], cwd=HERE,
                           capture_output=True, text=True)
        fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL")]
        print((p.stdout.strip().splitlines() or ["(mcheck printed nothing)"])[-1])
        if p.returncode != 0 and not fails:
            # review Dec 15 F7: mcheck stopped (DUPLICATE row, missing cand symbol) before comparing anything
            print(f"mcheck did not finish (rc {p.returncode}):\n  " + "\n  ".join((p.stdout + p.stderr).strip().splitlines()[-5:]))
            allok = False
        if os.path.exists(ver.build('results.json')):
            import json
            known = set(json.load(open(ver.build('results.json')))["fail_list"])
            newf = [l for l in fails if l[5:].split(":")[0].split(" @")[0] not in known]
            if newf:
                print("NEW FAILURES vs last full build:\n  " + "\n  ".join(newf))
                allok = False
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
