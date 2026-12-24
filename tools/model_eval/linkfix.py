#!/usr/bin/env python3
"""linkfix.py <src/file.cpp> [rounds=12] : resolve LNK2005 duplicates after a batch promotion.
For each `X.obj : error LNK2005: <sym> already defined in Y.obj`, one definition is removed: for a checked
function, from the file whose promotion header does NOT list it (the lister holds its PASS body); else from a
cls_stubs_* file; else from X. Only promoted files (src/cls_*.cpp) are edited.
Functions are matched by qualified name AND full parameter-type list (demangled); data by name:
`T name[] = ...;` becomes `extern T name[];`.
Prints what it changed; exits 0 when the link is clean, 1 otherwise."""
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import stubtypes, autostub
import glob, os, re, subprocess, sys
M = os.environ.get('PROMOTE_M', os.path.join(os.environ.get('U9E') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')), 'match'))
target = sys.argv[1]; rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 12
DEF = re.compile(r'^(?:[A-Za-z_][^;{}()#\n]*?\b)?((?:\w+::)+~?\w+)\s*\([^;{}]*\)\s*(?:const\s*)?\{', re.M)
DEM = re.compile(r'"(?:public|protected|private): (?:virtual )?(?:static )?(?:.*? )?__thiscall ((?:\w+::)+~?\w+)\(([^)]*)\)(?: const)?" \((\S+)\)')
def norm_types(a):
    """'int a, struct Foo *p' / 'int,struct Foo *' -> ('int', 'Foo*')"""
    out = []
    for x in a.split(','):
        x = re.sub(r'=.*', '', x).strip()
        x = re.sub(r'\b(struct|class|union|enum)\s+', '', x)
        if not re.fullmatch(r'.*[\s*&]\w+', x) or re.fullmatch(r'(unsigned|signed|const)?\s*\w+', x):
            pass
        else:
            x = re.sub(r'(?<=[\s*&])[A-Za-z_]\w*$', '', x)      # drop the parameter name
        x = re.sub(r'^const\s+((?:(?:unsigned|signed)\s+)?\w+)', r'\1 const', x)      # 'const T &' = the linker's 'T const &' (N2c)
        x = re.sub(r'\s+', '', x)
        if x and x != 'void': out.append(x)
    return tuple(out)
def params_at(txt, i):
    d, j = 0, i
    while j < len(txt):
        d += {'(': 1, ')': -1}.get(txt[j], 0); j += 1
        if d == 0: break
    return txt[i + 1:j - 1]
def drop_func(txt, name, types):
    for m in DEF.finditer(txt):
        if m.group(1) != name: continue
        if norm_types(params_at(txt, m.start() + m.group(0).index('('))) != types: continue
        i, d = m.end(), 1
        while i < len(txt) and d:
            d += {'{': 1, '}': -1}.get(txt[i], 0); i += 1
        return txt[:m.start()] + txt[i:].lstrip('\n'), True
    return txt, False
FUN_OF = {}
for l in open(os.path.join(M, 'manifest.tsv')):
    c = l.rstrip('\n').split('\t')
    if len(c) >= 5 and c[0] == 'func': FUN_OF[c[4]] = c[1].lower()
def owns(obj, fun):
    """The promotion header of src/<obj>.cpp lists fun (its last PASS was in that file)."""
    p = os.path.join(M, 'src', obj + '.cpp')
    if not fun or not os.path.exists(p): return False
    m = re.search(r'/\*.*?\*/', open(p).read(), re.S)    # review Dec 15 F13: the whole first comment, not 600 chars
    return bool(m) and re.search(r'\b' + re.escape(fun) + r'\b', m.group(0), re.I) is not None
def victim(x, y, mangled):
    """Which of the two objects loses the definition."""
    fun = FUN_OF.get(mangled)
    if owns(x, fun) and not owns(y, fun): return y
    if owns(y, fun) and not owns(x, fun): return x
    if y.startswith('cls_stubs_') and not x.startswith('cls_stubs_'): return y
    return x
def drop_data(txt, name):
    pat = re.compile(r'^([^\n;{}]*?\b' + re.escape(name) + r'\b\s*(\[[^\]]*\])?)\s*=[^;]*;', re.M)
    m = pat.search(txt)
    if not m:                                   # `int g_X;` without a value (Z19u/v): extern declaration instead
        un = re.compile(r'^(?![ \t]*(?:extern\s+(?!"C")|typedef\b|return\b|#|//))([A-Za-z_][^\n;{}()=]*?[\s*]' + re.escape(name) + r'\s*(?:\[[^\]]*\])?)\s*;', re.M)
        m = un.search(txt)
        if not m:                               # `int (__stdcall *g_X)(int);`, also inside extern "C" { }
            fp = re.compile(r'(extern\s+(?:"C"\s+)?)?(\b[A-Za-z_][\w \t*]*\(\s*(?:__\w+\s+)?\*\s*' + re.escape(name) + r'\s*\)\s*\([^()]*\)\s*;)')
            for m in fp.finditer(txt):
                if not m.group(1):
                    return txt[:m.start()] + 'extern ' + txt[m.start():], True
            return txt, False
        return txt[:m.start()] + ('' if m.group(1).startswith('extern') else 'extern ') + m.group(1) + ';' + txt[m.end():], True
    decl = m.group(1)
    if 'extern' not in decl: decl = 'extern ' + decl
    return txt[:m.start()] + decl + ';' + txt[m.end():], True
UNRES = re.compile(r'LNK2001: unresolved external symbol "(?:(?:public|protected|private): )?(?:virtual )?(?:static )?(?:(.*?) )?(__thiscall|__cdecl|__stdcall|__fastcall) ((?:\w+::)*(?:~?\w+|operator\S+?))\(([^)]*)\)\s*(const)?\s*"')
def placeholder(l):
    """A function the link needs but no file defines (an overload a promoted fix calls first, A4a/A6h/A6i):
    an empty body from the demangled signature."""
    m = UNRES.search(l)
    if not m: return None
    ret, cc, name, params, const = (m.group(1) or '').strip(), m.group(2), m.group(3), m.group(4), ' const' if m.group(5) else ''
    params = '' if params.strip() == 'void' else params
    if ret in ('', 'void'): body = '{}'
    elif ret.endswith('&') and '::operator' in name and ret[:-1].strip().split()[-1] == name.split('::')[-2]:
        body = '{ return *this; }'                    # A10i: Hv3::operator= (a by-reference self return)
    elif ret.endswith('&'): body = '{ return *(%s *)0; }' % ret[:-1].strip()
    else: body = '{ return *(%s *)0; }' % ret
    cc = '' if cc == '__thiscall' or '::' in name else cc + ' '
    return f'{ret + " " if ret else ""}{cc}{name}({params}){const} {body}'
UDATA = re.compile(r'LNK2001: unresolved external symbol "((?:(?:struct|class|union|enum) )?[^"()]*?)  (\w+)" \(\?')
def data_placeholder(l):
    """A global no file defines (O2b 2026-12-22: the worker's data stubs were overwritten): a zero definition from the
    demangled type. VC5 mangles `T x[]` and `T *x` alike, so `T *x` serves both."""
    c = re.search(r'LNK2001: unresolved external symbol _([A-Za-z]\w*)\s*$', l)       # an extern "C" function (sscanf51)
    if c: return 'extern "C" int __cdecl %s() { return 0; }' % c[1]
    m = UDATA.search(l)
    if not m or '::' in m[1]: return None
    t, n = m[1].strip(), m[2]; k = re.match(r'(?:const )?(struct|class|union|enum) (\w+)', t); pre = ''
    if k: pre = f'{k[1]} {k[2]}' + ('; ' if '*' in t or '&' in t else ' { int _[64]; }; ')
    if '&' in t or (k and k[1] == 'enum'): return None
    b = re.fullmatch(r'((?:unsigned )?(?:char|short|int|long)|float|double) \*', t)      # room for offsets inside it (535B20: +4 hit the next global)
    if b: return f'{b[1]} {n}[64];'
    return pre + (f'extern {t} {n}; {t} {n} = 0;' if re.search(r'(^|\* *)const$', t) or ('*' not in t and 'const' in t.split()) else f'{t} {n};')
STUBS = os.environ.get('LINKFIX_STUBS')          # src/cls_stubs_<rid>.cpp of the batch being promoted
_AREA = {}
for _f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cycle_*.tsv')):
    for _l in open(_f):
        _c = _l.split()
        if len(_c) >= 2 and _c[1].startswith('Area_'): _AREA[_c[1][5:].lower()] = _c[0]
def owner_stubs(l):
    """The stubs file of the area whose object references the symbol (P5: placeholders for A9a/A9d/A9l types had gone
    into A8b's stubs, which do not include those headers); else the promoting batch's file."""
    o = re.match(r'\s*(?:\S*[/\\])?(cls_area_([0-9a-f]+)_\w*)\.obj', l)
    rid = _AREA.get(o.group(2)) if o else None
    st = f'src/cls_stubs_{rid}.cpp' if rid else None
    return st if st and os.path.exists(os.path.join(M, st)) else STUBS
def incl(path, seen=None):
    """text of a file plus the cls/ headers it includes"""
    seen = seen if seen is not None else set(); fp = os.path.join(M, path)
    if path in seen or not os.path.exists(fp): return ''
    seen.add(path); t = open(fp, errors='replace').read()
    return t + ''.join(incl('include/' + h, seen) for h in re.findall(r'^\s*#\s*include\s+"([^"]+)"', t, re.M))
def place(st, p):
    """the file of this batch whose headers define the placeholder's class (split_stubs.py: the class headers cannot share a TU; N1b)"""
    m = re.search(r'\b(\w+)::', p)
    if not m or not st: return st
    d = re.compile(r'^\s*(?:struct|class|union)\s+' + re.escape(m[1]) + r'\b[^;{(]*\{', re.M)
    fs = [st] + sorted(os.path.relpath(f, M) for f in glob.glob(os.path.join(M, st[:-4] + '_*.cpp')))
    mt = re.search(r'\b' + re.escape(m[1]) + r'::(operator\W+?(?=\()|~?\w+)', p); mt = mt[1].strip() if mt else ''   # ElemSlot exists in many headers:
    has = lambda t: d.search(t) and re.sub(r'\s', '', mt) in re.sub(r'\s', '', t)                          # take one that declares the method (N2d acquire)
    for f in fs:
        if has(incl(f)): return f
    for f in fs:
        if d.search(incl(f)): return f
    hs = sorted(glob.glob(os.path.join(M, 'include', 'cls', '*.h')), key=lambda f: (os.path.basename(f)[:-2] != m[1], f))
    h = next((f for f in hs if d.search(open(f, errors='replace').read())), None)
    if not h: return st
    n = os.path.basename(h); f = f"{st[:-4]}_{n[:-2].lower()}.cpp"
    if not os.path.exists(os.path.join(M, f)): open(os.path.join(M, f), 'w').write(f'/* {os.path.basename(st)} placeholders that need cls/{n} (linkfix.py) */\n#include "cls/{n}"\n')
    return f
REJECTED = {}      # placeholder -> stub files whose headers refused it
DROPPED = set()          # functions whose placeholder did not compile where place() put it: next time self-contained (O2j M_007423C8)
qn = lambda t: (re.search(r'((?:\w+::)?~?\w+|\w+::operator\S+?)\s*\(', t) or [None, ''])[1]
for rnd in range(rounds):
    out = subprocess.run([sys.executable, 'try.py', target, '--quiet', '--no-equiv'], capture_output=True, text=True, cwd=M,
                         env=dict(os.environ, U9_NO_AUTOSTUB='1')).stdout     # the link build.py will do: no hidden stubs
    errs = [l for l in out.splitlines() if 'LNK2005' in l]
    if not errs and STUBS:
        need = {}; auto = []
        for l in out.splitlines():
            if 'LNK2001' not in l: continue
            p = placeholder(l)
            if not p: continue
            st = place(owner_stubs(l), p); sig = autostub.ok(l)
            if st in REJECTED.get(p, ()):          # two headers declare the class differently (O5g CvList::v004): use the file that asks for it
                ask = 'src/' + l.split('.obj')[0].strip() + '.cpp'
                if ask in REJECTED[p] or not ask.startswith('src/cls_stubs_') or not os.path.exists(os.path.join(M, ask)): continue
                st = ask
            ts = {n for _, n in autostub.KT.findall(sig or '')} | {c for c in [re.match(r'[^(]*?(\w+)::', p)] if c for c in [c[1]]}
            known = incl(st) if sig else ''
            if sig and (qn(p) in DROPPED or any(not re.search(r'\b(?:struct|class|union)\s+' + t + r'\b', known) for t in ts)):   # a type no header has: self-contained file (O2g)
                auto.append(sig); continue
            need.setdefault(st, []).append(p)
        added = 0
        if auto:
            n = autostub.add(os.path.join(M, STUBS[:-4] + '_auto.cpp'), auto); added += bool(n)
            print(f"  added {n} self-contained placeholders to {os.path.basename(STUBS)[:-4]}_auto.cpp")
        dat = [q for q in dict.fromkeys(data_placeholder(l) for l in out.splitlines() if 'LNK2001' in l) if q]
        if dat:                                   # own file: no headers, so no type clashes
            dp = os.path.join(M, STUBS[:-4] + '_data.cpp'); old = open(dp).read() if os.path.exists(dp) else '/* globals no file defines (linkfix.py) */\n'
            new = [q for q in dat if q not in old]
            fw = lambda q: re.match(r'(?:struct|class|union) (\w+) \{ int _\[64\]; \}; ', q)
            for i, q in enumerate(new):               # a type defined twice in the file
                k = fw(q)
                if k and (k[0].strip() in old or any(k[0].strip() in x for x in new[:i])): new[i] = q[len(k[0]):]
            if new:
                open(dp, 'w').write(old + '\n'.join(new) + '\n'); added += 1
                print(f"  added {len(new)} data placeholders to {os.path.basename(dp)}")
        for st, ps in need.items():
            sp = os.path.join(M, st); txt = open(sp).read()
            new = [p for p in dict.fromkeys(ps) if p not in txt]
            for q in list(new):                                       # class defined only in the promoted .cpp (N1k)
                for d in stubtypes.need(q, incl(st) + '\n'.join(new), sp): new.insert(new.index(q), d)
            if new:
                open(sp, 'w').write(txt.rstrip('\n') + '\n// linkfix: unresolved, placeholder\n' + '\n'.join(new) + '\n')
                for p in new: print(f"  added placeholder to {st}: {p}")
                added += 1
        if added: continue
    if not errs:
        bad = [l for l in out.splitlines() if 'error' in l]
        # a one-line placeholder of this batch that does not compile (its type is in another header: O2b O2e O2g O2h): drop it, the
        # next round finds it unresolved and places it by its type
        m = STUBS and next((m for m in (re.search(r'(src/cls_stubs_\w+\.cpp)\((\d+)\) : error C(2027|2061|2065|2079|2039|2143|2146|2509)', l) for l in bad) if m), None)
        if m and m[1].startswith(STUBS[:-4]):
            fp = os.path.join(M, m[1]); L = open(fp).read().split('\n'); i = int(m[2]) - 1
            if i < len(L) and re.match(r'(?!\s*(?:#|//|struct\s+\w+\s*[{;]|class\s+\w+\s*[{;])).*\)[^;]*\{.*\}\s*$', L[i]):
                print(f"  dropped a placeholder that does not compile from {os.path.basename(fp)}: {L[i][:90]}"); DROPPED.add(qn(L[i])); del L[i]
                open(fp, 'w').write('\n'.join(L)); continue
        # an OLDER batch's one-line placeholder whose signature no longer fits the class (C2556 other return type, C2511 no such
        # overload; O3a: cls_stubs_S11e v148 v104 v0AC): the header is right, the placeholder goes; if still needed it comes back
        m = next((m for m in (re.search(r'(src/cls_stubs_\w+\.cpp)\((\d+)\) : error C(2556|2511)', l) for l in bad) if m), None)
        if m:
            fp = os.path.join(M, m[1]); L = open(fp).read().split('\n'); i = int(m[2]) - 1
            if i < len(L) and re.match(r'[^{;#]*\w+::~?\w+\([^{;]*\)\s*\{\s*(?:return\s+[^;{}]*;)?\s*\}\s*$', L[i]):
                print(f"  dropped an old placeholder that no longer fits its class from {os.path.basename(fp)}: {L[i][:90]}"); REJECTED.setdefault(L[i].strip(), set()).add(m[1]); del L[i]
                open(fp, 'w').write('\n'.join(L)); continue
        print(f"round {rnd}: {'clean' if not bad else 'other errors: ' + bad[0][:200]}")
        sys.exit(0 if not bad else 1)
    changed = 0
    for l in errs:
        x = l.split('.obj')[0].strip()
        ym = re.search(r'already defined in (\S+)\.obj', l)
        y = ym.group(1) if ym else x
        mm = re.search(r'\((\?\S+)\)', l)
        obj = victim(x, y, mm.group(1) if mm else None)
        src = os.path.join(M, 'src', obj + '.cpp')
        if not obj.startswith('cls_') or not os.path.exists(src): continue
        txt = open(src).read()
        m = DEM.search(l)
        if m:
            txt, ok = drop_func(txt, m.group(1), norm_types(m.group(2))); what = f"{m.group(1)}({m.group(2)})"
        else:
            s = re.search(r'LNK2005: (?:"[^"]*" \()?\??_?(\w+)', l)
            if not s: continue
            what = s.group(1).lstrip('?')
            txt, ok = drop_data(txt, what)
            if not ok:                          # extern "C" function body: drop the definition line(s)
                cf = re.compile(r'^extern\s+"C"[^;{}\n]*\b' + re.escape(what) + r'\s*\([^;{}]*\)\s*\{[^{}]*\}[ \t]*\n?', re.M)
                txt, k = cf.subn('', txt, count=1); ok = k > 0
            if not ok and obj.startswith('cls_stubs_'):      # a free C++ function defined in two stub files (N2d f501470); only when unambiguous
                cf = re.compile(r'^[A-Za-z_][^;{}#\n]*?\b' + re.escape(what) + r'\s*\([^;{}]*\)\s*\{[^{}]*\}[ \t]*\n?', re.M)
                if len(cf.findall(txt)) == 1: txt = cf.sub('', txt); ok = True
        if ok:
            open(src, 'w').write(txt); changed += 1
            print(f"  removed {what} from {obj}.cpp")
    if not changed:
        print("unresolvable LNK2005:", errs[0][:200]); sys.exit(1)
sys.exit(1)
