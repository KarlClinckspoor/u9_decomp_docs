#!/usr/bin/env python3
"""promote_class.py <run_id> <Class> : promote a class worker's PASSes into match/ (M env PROMOTE_M overrides).

1. For each function, the file of its LAST PASS in attempts.csv (any name, all*.cpp included).
2. Each such file is copied ONCE to src/cls_<class>_<stem>.cpp (includes rewritten to cls/).
   Headers the class header includes from scratch/ (e.g. Base_*.h) are copied to include/cls/ too.
3. Rows: func rows of the functions whose last PASS is that file (from <stem>.tsv, else <HEX>.tsv,
   else all.tsv) + stub/bss rows not already in manifest (by va+cand).
4. Stubs: the run's src/eval_stubs.cpp -> src/cls_stubs_<run>.cpp.
5. Duplicate definitions across the new files are removed. A checked function (func row whose mangled
   name it defines) keeps the body from the file with its latest PASS; error if no copy passed. Other
   definitions: a class file beats the stubs file, then the longest body wins.
6. Link loop (3 rounds): LNK2005 between new files -> drop the shorter body; LNK2001 for symbols of
   this class -> an empty stub generated from the demangled signature goes into the stubs file.
7. Refuses rows that give an existing mangled symbol a second VA. Then try.py on each file."""
import glob, csv, os, re, sys, subprocess
U9E = os.environ.get('U9E') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
M = os.environ.get('PROMOTE_M', os.path.join(U9E, "match"))
rid, cls = sys.argv[1:3]
lc = cls.lower(); tag = rid.split('_')[0]
run = os.path.join(U9E, f"match_eval_{rid}"); scr = os.path.join(run, 'scratch')
rs = list(csv.DictReader(open(os.path.join(run, "attempts.csv"))))
_done = {l.split('\t')[2].upper() for l in open(os.path.join(M, 'manifest.tsv')) if l.startswith('func\t')}
# chk_<x>.cpp = a worker's re-check of a posted sibling, not new work (N1k); a function that is not posted yet still counts (N2j 5DDC40)
rs = [r for r in rs if not (os.path.basename(r['file']).startswith('chk') and (re.search(r'00[0-9a-fA-F]{6}', r['function']) or [''])[0].upper() in _done)]
FUNRE = re.compile(r'FUN_[0-9a-fA-F]{8}')
last, fflags, ptime = {}, {}, {}
_ROWNAME = {}                                # A10j/k: func-row name -> FUN_<va> (UAM_vf058, Crc32_BuildTable_004AEF90)
for _t in glob.glob(os.path.join(scr, '*.tsv')):
    for _l in open(_t):
        _c = _l.rstrip('\n').split('\t')
        if len(_c) > 2 and _c[0] == 'func' and re.fullmatch(r'(?:0x)?[0-9A-Fa-f]{5,8}', _c[2]):
            _ROWNAME.setdefault(_c[1], 'FUN_%08x' % int(_c[2], 16))
def _fnorm(n):
    if FUNRE.fullmatch(n): return n
    m = re.fullmatch(r'FUN_([0-9a-fA-F]{5,7})', n)                       # FUN_5793c0
    if m: return 'FUN_%08x' % int(m.group(1), 16)
    if n in _ROWNAME: return _ROWNAME[n]
    m = re.search(r'_(00[0-9A-Fa-f]{6})$', n)                           # Crc32_BuildTable_004AEF90
    return 'FUN_%08x' % int(m.group(1), 16) if m else n
import hashlib
def _sha12(f):
    return hashlib.sha1(open(os.path.join(run, f), 'rb').read()).hexdigest()[:12]
stale, asof, gone = {}, {}, {}
for r in rs:
    r['function'] = _fnorm(r['function'])
    if r['result'] == 'PASS' and FUNRE.fullmatch(r['function']) and not os.path.exists(os.path.join(run, r['file'])):
        gone[r['function'].lower()] = r['file']; continue   # S1a small3.cpp: deleted after its PASS; reported below
    if r['result'] == 'PASS' and FUNRE.fullmatch(r['function']) and os.path.exists(os.path.join(run, r['file'])):   # A7c: worker deleted all.cpp
        # review Dec 15 F3: the file must still be what passed; an edit after the PASS is not promoted
        if (r.get('sha1') or '').strip() and r['sha1'].strip() != _sha12(r['file']):
            stale[r['function'].lower()] = r['file']; last.pop(r['function'].lower(), None); continue
        stale.pop(r['function'].lower(), None)
        last[r['function'].lower()] = r['file']
        ptime[(r['file'], r['function'].lower())] = r['time']
        fflags[r['file']] = (r.get('flags') or '').strip()
        asof[r['file']] = (r.get('as') or '').strip()   # S3: passed as a replacement of an existing src file
for fn, f in sorted(gone.items()):
    if fn not in last:
        print(f"  MISSING PASS FILE {fn}: {f} passed but no longer exists; not promoted, re-run try.py on a surviving copy")
for fn, f in sorted(stale.items()):
    print(f"  STALE PASS {fn}: {f} changed after its PASS (sha1 differs); not promoted, re-run try.py on it")
files = {}
for fn, f in last.items(): files.setdefault(f, []).append(fn)

def put_header(h, txt, who):
    """write include/cls/<h>; if match/ has other content: 3-way merge against the copy the run started from (2026-12-21, B1a/B1b).
    The full build of the post checks every file that includes it."""
    import tempfile
    dst = os.path.join(M, 'include', 'cls', h); base = os.path.join(run, 'include', 'cls', h)
    if os.path.exists(dst) and open(dst).read() != txt:
        cur = open(dst).read()
        have = {l.strip() for l in txt.split('\n')}; old = [l.strip() for l in cur.split('\n') if len(l.strip()) > 3]
        same = os.path.exists(base) and open(base).read() == cur     # nobody changed it since the run started: the worker's version is an edit (O2j)
        cn = lambda t: set(re.findall(r'^(?:struct|class|union|enum)\s+(\w+)\s*[:{]', t, re.M))
        if cn(cur) and not cn(cur) & cn(txt): same = False           # a new thin header under an existing name although the run had a copy of the old one (O7h Region_4F6C90.h)
        if old and not same and sum(l not in have for l in old) > len(old) * 0.5:   # N3c: a NEW header under the name of an existing one: keep both
            names = lambda t: set(re.findall(r'^(?:struct|class|union|enum)\s+(\w+)\s*[:{]', t, re.M))
            if names(cur) & names(txt): sys.exit(f"include/cls/{h}: unrelated file of {rid} defines the same classes {sorted(names(cur) & names(txt))}: merge by hand")
            txt = cur.rstrip('\n') + f'\n\n// ---- {rid} ----\n' + txt
            print(f"  header of {rid} appended to include/cls/{h}"); open(dst, 'w').write(txt); return
        if not os.path.exists(base): sys.exit(f"include/cls/{h} exists with other content ({who} of {rid} include it): rename by hand")
        if open(base).read() != cur:
            if open(base).read() == txt: return                      # the worker did not change it, a later batch did: keep ours
            fs = []
            for t in (cur, open(base).read(), txt):
                f = tempfile.NamedTemporaryFile('w', suffix='.h', delete=False); f.write(t); f.close(); fs.append(f.name)
            r = subprocess.run(['git', 'merge-file', '-p', *fs], capture_output=True, text=True); [os.remove(f) for f in fs]
            if r.returncode: sys.exit(f"include/cls/{h}: merge conflict ({who} of {rid}): merge by hand")
            txt = r.stdout
        print(f"  header changed by {rid}: include/cls/{h}")
    open(dst, 'w').write(txt)

# headers
os.makedirs(os.path.join(M, 'include', 'cls'), exist_ok=True)
hdr = open(os.path.join(scr, f'{cls}.h')).read()
extra_h = [h for h in re.findall(r'#\s*include\s+"([^"/]+\.(?:h|inc))"', hdr) if os.path.exists(os.path.join(scr, h))]   # A7b: vt_pos.inc
for h in extra_h:
    put_header(h, open(os.path.join(scr, h)).read(), 'class headers')
INC = re.compile(r'^(\s*#\s*include\s+)"(?:\.\./scratch/|scratch/)?(' + '|'.join(map(re.escape, [cls + '.h'] + extra_h)) + r')"', re.M)
fix = lambda s: INC.sub(lambda m: f'{m.group(1)}"cls/{m.group(2)}"', s)
open(os.path.join(M, 'include', 'cls', f'{cls}.h'), 'w').write(fix(hdr))
def src_text(f, seen=()):
    """Text of a passed file with every #include "X.cpp" replaced by that file's text: same translation unit as the one try.py
    passed, but complete in match/ (O4a all9.cpp, O4j all_O4j.cpp: the included files do not exist there)."""
    p = os.path.normpath(os.path.join(run, f))
    if p in seen: raise SystemExit(f"include loop: {p}")
    def put(m):
        for d in (os.path.dirname(p), run, scr):
            q = os.path.normpath(os.path.join(d, m.group(1)))
            if os.path.exists(q): return src_text(os.path.relpath(q, run), seen + (p,)).rstrip('\n')
        raise SystemExit(f"{f}: included file {m.group(1)} not found")
    return re.sub(r'^[ \t]*#[ \t]*include[ \t]+"([^"\n]+\.cpp)"[^\n]*$', put, open(p).read(), flags=re.M)
# scratch headers the promoted sources include besides the class header (P3: Area_X_p3.h variants, which
# may include the class header themselves): copy them too, with their own includes rewritten
src_h = []
for f in list(files) + [os.path.join(run_src, 'eval_stubs.cpp') for run_src in [os.path.join(scr, '..', 'src')]]:   # NEW header included as "cls/X.h" (O21b): copy it as it is
    if not os.path.exists(f if os.path.isabs(f) else os.path.join(scr, f)): continue
    for h in re.findall(r'^\s*#\s*include\s+"cls/([^"/]+\.h)"', open(f if os.path.isabs(f) else os.path.join(scr, f), errors='replace').read(), re.M):
        d = os.path.join(M, 'include', 'cls', h)
        if not os.path.exists(d) and os.path.exists(os.path.join(scr, h)): open(d, 'w').write(open(os.path.join(scr, h)).read()); print(f"  new header {h} (included as cls/{h}) copied")
for f in files:
    for h in re.findall(r'^\s*#\s*include\s+"(?:\.\./scratch/|scratch/)?([^"/]+\.h)"', src_text(f), re.M):
        if h not in extra_h and h != cls + '.h' and h not in src_h and os.path.exists(os.path.join(scr, h)): src_h.append(h)
for h in (x for L in (extra_h, src_h) for x in L):                             # headers included by those headers (N3k: Class_00748F08.h -> Class_007483E8.h)
    for g in re.findall(r'#\s*include\s+"(?:\.\./scratch/|scratch/)?([^"/]+\.h)"', open(os.path.join(scr, h)).read()):
        if g not in extra_h and g not in src_h and g != cls + '.h' and os.path.exists(os.path.join(scr, g)): src_h.append(g)
if src_h:
    extra_h += src_h
    INC = re.compile(r'^(\s*#\s*include\s+)"(?:\.\./scratch/|scratch/)?(' + '|'.join(map(re.escape, [cls + '.h'] + extra_h)) + r')"', re.M)
    for h in src_h:
        put_header(h, fix(open(os.path.join(scr, h)).read()), 'sources')

# sources + rows
def rows_of(path):
    stem = path[:-4]
    base = re.sub(r'_\d+$', '', os.path.basename(stem))
    hexn = [os.path.join(os.path.dirname(stem), f'{int(base, 16):08x}.tsv')] if re.fullmatch(r'[0-9A-Fa-f]{5,8}', base) else []
    for t in [stem + '.tsv', re.sub(r'_\d+$', '', stem) + '.tsv'] + hexn + [os.path.join(scr, 'all.tsv')]:   # Z15a: 655E70.cpp + 00655e70.tsv
        if os.path.exists(t):
            R = [l.rstrip('\n').split('\t') for l in open(t) if l.strip()]
            for r in R:                      # A5j: a descriptive func row name (Map_IterateObjects_004C1AD0) was dropped
                if r[0] == 'func' and len(r) > 2 and not FUNRE.fullmatch(r[1]): r[1] = 'FUN_%08x' % int(r[2], 16)   # A10j: FUN_5793c0
            return R
    return []
out = {}                                     # served path -> text
srcof = {}                                   # served path -> run file it came from
rows, funcs = [], set(last)
for f, fns in sorted(files.items()):
    p = f'src/cls_{lc}_{os.path.basename(f)[:-4].lower()}.cpp'
    srcof[p] = f
    body = fix(src_text(f))
    # review Dec 15 F4: one marker only (vc5 reads the first): the file's own flags + the attempt's --flags
    own = re.search(r'\A(?:[^\n]*\n){0,4}?(// vc5flags:([^\n]*)\n)', body)
    fl = ((own.group(2).split('   ')[0].split() if own else []) + (fflags.get(f) or '').split())
    fl = list(dict.fromkeys(fl))
    if own: body = body[:own.start(1)] + body[own.end(1):]
    out[p] = (f'// vc5flags: {" ".join(fl)}\n' if fl else '') + \
             f'/* {cls}: {", ".join(sorted(fns))} ({rid}) */\n' + body
    got = rows_of(os.path.join(run, f))
    miss = {fn.lower() for fn in fns} - {r[1].lower() for r in got if r[0] == 'func'}
    if miss:                                 # Z15k: 52D7F0_2.cpp's rows were in C.tsv, 52D9C0_4.cpp's in 52D9C0_2.tsv
        for t in sorted(glob.glob(os.path.join(scr, '*.tsv')), key=os.path.getmtime, reverse=True):
            for l in open(t):
                r = l.rstrip('\n').split('\t')
                if len(r) >= 5 and r[0] == 'func' and r[1].lower() in miss:
                    got.append(r); miss.discard(r[1].lower())
                    got += [x.rstrip('\n').split('\t') for x in open(t) if x.split('\t')[0] in ('stub', 'bss')]
    for r in got:
        if r[0] == 'func' and (r[1].lower() not in fns): continue
        if r[0] == 'func' and len(r) > 4 and re.fullmatch(r'_\$E\d+', r[4]):   # dynamic initialisers: every file has
            r = r[:4] + [f'{r[4]}@{os.path.basename(p)[:-4]}'] + r[5:]         # its own _$E1 (A4e 5C43A0, A8k 5D5420)
        if r[0] == 'func' and len(r) > 3:       # the index decides the size: 6434F0 was matched over 52 of its 86 bytes (2026-12-22)
            sys.path.insert(0, M); import fnindex
            n_ = fnindex.size(int(r[2], 16)); g_ = (fnindex.load().get(int(r[2], 16)) or {}).get('grouping')
            if n_ and int(r[3]) < n_ and g_ not in ('dead', 'unindexed'): print(f"  SIZE {r[2]}: row says {r[3]} B, index {n_} B: index used"); r[3] = str(n_)
        rows.append(r)
stubp = f'src/cls_stubs_{tag}.cpp'
st = os.path.join(run, 'src', 'eval_stubs.cpp')
stubs = open(st).read() if os.path.exists(st) else ''
# <run>/EXTRA_STUBS: further stub files of the run (scratch names, one per line), each posted as its own src/cls_stubs_<run>_<stem>.cpp (2026-12-22)
extras = [x.strip() for x in open(os.path.join(run, 'EXTRA_STUBS'))] if os.path.exists(os.path.join(run, 'EXTRA_STUBS')) else []
xtext = {x: open(os.path.join(scr, x)).read() for x in extras if x}
# scratch headers only the stubs include (decls for a worker's failed large attempt, Z14a/b): copy them to
# include/cls/ too, else the stubs file includes ../scratch/X.h, which does not exist in match/
for h in re.findall(r'^\s*#\s*include\s+"(?:\.\./scratch/|scratch/)([^"/]+\.h)"', '\n'.join([stubs] + list(xtext.values())), re.M):
    if h in extra_h or h == cls + '.h' or not os.path.exists(os.path.join(scr, h)): continue
    put_header(h, open(os.path.join(scr, h)).read(), 'stubs'); extra_h.append(h)
INC = re.compile(r'^(\s*#\s*include\s+)"(?:\.\./scratch/|scratch/)?(' + '|'.join(map(re.escape, [cls + '.h'] + extra_h)) + r')"', re.M)
stubs = fix(stubs)
for x_, t_ in xtext.items(): open(os.path.join(M, 'src', f'cls_stubs_{tag}_x_{os.path.splitext(x_)[0].lower()}.cpp'), 'w').write(fix(t_))
# one definition per line: DEF below only sees a definition at the start of a line (Z21b: three stubs on one line)
MULTI = re.compile(r'^[ \t]*(?!struct\b|class\b|union\b|extern\b|namespace\b)(?:[^{};\n]*\([^{}\n]*\)[^{};\n]*\{[^{}\n]*\}[ \t]*){2,}$', re.M)
stubs = MULTI.sub(lambda m: re.sub(r'\}[ \t]*(?=\S)', '}\n', m.group(0).strip()), stubs)
# worker placeholders that would clash: a Win32 _imp__X another batch's stubs already define (A8h vs A8f), and a
# free function whose real body a promoted source has (A8i f411180; dedupe() below only sees Class::member)
others = ''.join(open(f).read() for f in glob.glob(os.path.join(M, 'src', 'cls_stubs_*.cpp'))
                 if os.path.basename(f) != os.path.basename(stubp))
srcs0 = '\n'.join(v for k, v in out.items() if k != stubp)
# a definition of NAME: at a line start, only type words before it, a flat parameter list, then '{'
# (not a call inside `if (... NAME(a, b)) != 0) {`, which the looser pattern took for a body: A8e f711510_5E0190)
def DEFAT(name):
    return (r'^[ \t]*(?:[\w*&<>,]+[ \t*&]+)*' + r'(?<![\w:])' + re.escape(name)
            + r'\s*\([^;{}()]*\)\s*(?:const\s*)?\{')
def _clash(l):
    if re.match(r'\s*(//|#)', l): return None
    m = re.search(r'\b(_imp__\w+)\s*\(', l)
    if m and re.search(r'\b' + re.escape(m.group(1)) + r'\s*\([^;{}]*\)\s*\{', others):
        return f'// defined in another cls_stubs file: '
    if re.match(r'\s*~?\w+\s*\(', l): return None            # no return type: an inline constructor inside a class (O3d W_4B16)
    m = re.match(r'^[^:{}()]*?\b(\w+)\s*\(([^{}]*)\)\s*\{[^{}]*\}\s*$', l)
    if m and '::' not in l and re.search(DEFAT(m.group(1)), srcs0, re.M):
        return f'// real body in a promoted source: '
    return None
stubs = '\n'.join((c + l) if (c := _clash(l)) else l for l in stubs.split('\n'))
# one-line `struct X {...};` in the stubs that the promoted headers also define: the worker's stubs did not include the
# header, match's do (A10a Fx_624ce0, C2011) -> keep a forward declaration only
_hdrs = hdr + ''.join(open(os.path.join(scr, h)).read() for h in extra_h if os.path.exists(os.path.join(scr, h)))
def _undup(m):
    nm = m.group(2)
    if not re.search(r'\b(?:struct|class|union)\s+' + re.escape(nm) + r'\b[^;{]*\{', _hdrs): return m.group(0)
    _undone.append(nm)
    return f'{m.group(1)} {nm};'
_undone = []
# Pk_ class-pack run headers include every class header of the bundle, which may clash with each other (S1a:
# Rec12 in Class_00745360.h vs UAMC_GRM.h); the worker's stubs already include the headers they need
if not cls.startswith('Pk_'): stubs = re.sub(r'\b(struct|class|union)\s+(\w+)\s*(?::[^{;]*)?\{[^{}]*\}\s*;', _undup, stubs)
# the stubs still use those types (A14i: V3_536C00::operator- body, C2027) -> include the header that defines them
if _undone and f'#include "cls/{cls}.h"' not in stubs:
    stubs = f'#include "cls/{cls}.h"\n' + stubs
# keep the one-line placeholders linkfix appended to match's copy on an earlier promotion; re-promoting
# (P2/P3 fixes) rewrote the file from the worker's stubs and lost them one overload at a time (55DF20, 4C7360, 5C4100)
old_st = os.path.join(M, stubp)
if os.path.exists(old_st):
    have = {re.sub(r'\bstruct\s+|\s+', '', l) for l in stubs.splitlines()}
    keep = [l for l in open(old_st).read().splitlines()
            if re.match(r'^[^#/{};\n][^{};\n]*\([^{}\n]*\)[^{};\n]*\{[^{}\n]*\}\s*$', l)
            and re.sub(r'\bstruct\s+|\s+', '', l) not in have]
    srcs = '\n'.join(v for k, v in out.items() if k != stubp)
    def defined_in_src(l):                   # A8i: a free f411180 placeholder came back over all.cpp's real body
        m = re.search(r'([~\w]+(?:::[~\w]+)*)\s*\(', l)
        return m and re.search(DEFAT(m.group(1)), srcs, re.M)
    keep = [l for l in keep if not defined_in_src(l)]
    if keep:
        stubs = stubs.rstrip('\n') + '\n// kept from the previous promotion (linkfix placeholders)\n' + '\n'.join(keep) + '\n'
        # the kept placeholders may need the header the old file included (P5: A9l Base_4231F0 without cls/Area_420240.h)
        have_inc = set(re.findall(r'^\s*#\s*include\s+(\S+)', stubs, re.M))
        incs = [l for l in open(old_st).read().splitlines()
                if re.match(r'^\s*#\s*include\s+', l) and re.match(r'^\s*#\s*include\s+(\S+)', l).group(1) not in have_inc]
        if incs: stubs = '\n'.join(incs) + '\n' + stubs
def pk_includes(t):
    """Pk_ runs (S1): the run header is never included (its class headers clash); instead include each bundle header
    that defines a class the stubs qualify (X::) but do not define themselves (S1b C_007542F8, S1c Sub_0074DC0C)."""
    if not cls.startswith('Pk_'): return t
    have = set(re.findall(r'^\s*#\s*include\s+"cls/([^"]+)"', t, re.M))
    seen, todo, txt = set(), list(have), t       # everything the stubs see already, nested includes too (S1e)
    while todo:
        h = todo.pop()
        f = os.path.join(M, 'include', 'cls', h)
        if h in seen or not os.path.exists(f): continue
        seen.add(h); x = open(f).read(); txt += x
        todo += re.findall(r'^\s*#\s*include\s+"(?:cls/)?([^"/]+)"', x, re.M)
    add = []
    for nm in sorted(set(re.findall(r'(?<![\w:])(\w+)::~?\w+\s*\(', t))):
        if re.search(r'\b(?:struct|class|union)\s+' + re.escape(nm) + r'\b[^;{]*\{', txt): continue
        for h in extra_h:
            f = os.path.join(M, 'include', 'cls', h)
            if h in have or h in add or not os.path.exists(f): continue
            if re.search(r'\b(?:struct|class|union)\s+' + re.escape(nm) + r'\b[^;{]*\{', open(f).read()):
                add.append(h); break
    return ''.join(f'#include "cls/{h}"\n' for h in add) + t
out[stubp] = pk_includes(stubs)

# top-level function definitions: (start, end, qualified name)
DEF = re.compile(r'^(?:[A-Za-z_][^;{}()#\n]*?\b)?((?:\w+::)+~?\w+)\s*\([^;{}]*\)\s*(?:const\s*)?\{', re.M)
def _params(txt, i):
    d, j = 0, i
    while j < len(txt):
        d += {'(': 1, ')': -1}.get(txt[j], 0); j += 1
        if d == 0: break
    ps = []
    for a in txt[i + 1:j - 1].split(','):
        a = re.sub(r'=.*', '', a).strip()
        a = re.sub(r'(?<=[\s*&])[A-Za-z_]\w*$', '', a)
        ps.append(re.sub(r'\s+', '', a))
    return tuple(x for x in ps if x and x != 'void')
def defs(txt):
    res = []
    for m in DEF.finditer(txt):
        i, d = m.end(), 1
        while i < len(txt) and d:
            d += {'{': 1, '}': -1}.get(txt[i], 0); i += 1
        res.append((m.start(), i, (m.group(1), _params(txt, m.start() + m.group(0).index('(')))))
    return res
def drop(p, name):
    for s, e, n in defs(out[p]):
        if n == name:
            out[p] = out[p][:s] + out[p][e:].lstrip('\n'); return True
    return False
def mangled_prefix(q):
    parts = q.split('::'); m, scope = parts[-1], parts[-2::-1]
    if m == parts[-2]: return '??0' + '@'.join(scope) + '@@'
    if m == '~' + parts[-2]: return '??1' + '@'.join(scope) + '@@'
    return '?' + m + '@' + '@'.join(scope) + '@@'
def pass_rank(p, n):
    """Latest PASS time of a checked function this definition implements, from the file p came from."""
    pre = mangled_prefix(n[0])
    fns = {r[1].lower() for r in rows if r[0] == 'func' and len(r) > 4 and r[4].startswith(pre)}
    if not fns: return None                 # not a checked function (helper, inline stub)
    return max((ptime.get((srcof.get(p), fn), '') for fn in fns), default='')
def dedupe():
    where = {}
    for p, t in out.items():
        for s, e, n in defs(t):
            if re.match(r'\s*(?:__forceinline|inline)\b', t[s:e]): continue   # S10d: a body to inline in this file is not a duplicate
            where.setdefault(n, []).append((p != stubp, e - s, p))
    for n, occ in where.items():
        if len(occ) > 1:
            ranks = [(pass_rank(p, n), (cf, ln, p)) for cf, ln, p in occ]
            if any(r is not None for r, _ in ranks):
                if not any(r for r, _ in ranks):
                    raise SystemExit(f"DEDUPE ERROR: {n[0]}{n[1]} is defined in {[p for *_, p in occ]} "
                                     "and none of those files has a PASS for it: fix by hand")
                keep = max(ranks, key=lambda x: (x[0] or '', x[1]))[1][2]   # latest PASS wins
            else:
                keep = sorted(occ, reverse=True)[0][2]                     # class file, then longest
            if os.environ.get('PROMOTE_DRY') or len({x[2] for x in occ}) > 1:
                print(f"  dedupe {n[0]}: keep {keep} (pass {pass_rank(keep, n)}) over "
                      f"{[(p, pass_rank(p, n)) for _, _, p in occ if p != keep]}")
            for _, _, p in occ:
                if p != keep: drop(p, n)
dedupe()

if os.environ.get('PROMOTE_DRY'):
    raise SystemExit("PROMOTE_DRY: stopped before writing")

# rows: skip known, refuse a second VA for a known symbol
man = open(os.path.join(M, 'manifest.tsv')).read().splitlines()
have = {(c[2].upper(), c[4]) for c in (x.split('\t') for x in man) if len(c) >= 5}   # review F16: VAs upper-cased
va_of = {}
for x in man:
    c = x.split('\t')
    if len(c) >= 5 and c[4]: va_of.setdefault(c[4], c[2])
new, refused = [], []
# func rows first, and a func row replaces a stub row for the same VA + symbol already in the manifest (Z21v: the ctor's
# tsv had vf004 as a stub, so the real function was taken for a duplicate and never checked)
rows.sort(key=lambda r: r[0] != 'func')
fkeys = {(r[2].upper(), r[4]): r for r in rows if r[0] == 'func' and len(r) > 4}
upg = 0
for i, x in enumerate(man):
    c = x.split('\t')
    if len(c) > 4 and c[0] == 'stub' and (c[2].upper(), c[4]) in fkeys:
        man[i] = '\t'.join(fkeys[(c[2].upper(), c[4])]); upg += 1
if upg:
    open(os.path.join(M, 'manifest.tsv'), 'w').write('\n'.join(man) + '\n')
    print(f"  {upg} stub row(s) replaced by their func row")
for r in rows:
    if len(r) < 5: continue
    k = (r[2].upper(), r[4])
    if k in have: continue
    # ??_C@ rows: without /Gf the original has one copy of a literal per use (O7j 5DFEC0); mcheck literal_equal compares the text itself
    if not r[4].startswith('??_C@') and r[4] in va_of and va_of[r[4]].upper() != r[2].upper():
        refused.append(r); continue
    have.add(k); va_of.setdefault(r[4], r[2]); new.append('\t'.join(r))

def write():
    if stubp in out: out[stubp] = pk_includes(out[stubp])   # placeholders linkfix just appended
    for p, t in out.items():
        open(os.path.join(M, p), 'w').write(t)
write()
with open(os.path.join(M, 'manifest.tsv'), 'a') as f:
    for l in new: f.write(l + '\n')
print(f"{cls}: {len(funcs)} functions, {len(new)} rows added; files {sorted(out)}")
for r in refused:
    print(f"  REFUSED row (symbol already at {va_of[r[4]]}): {chr(9).join(r)}  -> rename the worker's type")

# link loop
def add_cls_include():
    """Put #include "cls/<cls>.h" at the TOP of the stubs file and drop one-line struct definitions or
    forward declarations there that the header also defines (Z16b: worker stubs had their own
    `struct Name { ... };`, so appending the include gave C2011 and blocked the whole build)."""
    inc = f'#include "cls/{cls}.h"\n'
    if cls.startswith('Pk_'): out[stubp] = pk_includes(out[stubp]); return   # see _undone and pk_includes
    if inc in out[stubp]: return
    h = fix(hdr)
    def dup(m):
        return '' if re.search(r'\b(?:struct|class)\s+' + m.group(2) + r'\b[^;]*\{', h) else m.group(0)
    out[stubp] = inc + re.sub(r'^(struct|class)\s+(\w+)\s*(?:\{[^\n]*\})?\s*;[ \t]*\n', dup, out[stubp], flags=re.M)
def try_(p):
    # no try.py auto-stubs here: the link loop must see the LNK2001s build.py will hit (Z14d: 26 base-class slots)
    return subprocess.run([sys.executable, 'try.py', p, '--quiet', '--no-equiv'], capture_output=True, text=True, cwd=M,
                          env=dict(os.environ, U9_NO_AUTOSTUB='1')).stdout
def _sbody(ret):
    """stub body for RET (A10c: a struct by value got `return 0`, C2664): void {}, scalar/pointer 0, else through null"""
    ret = (ret or '').strip()
    if not ret or ret == 'void': return '{}'
    if ret.endswith('*') or re.fullmatch(r'(?:(?:unsigned|signed|const)\s+)*(?:char|short|int|long|float|double|bool|__int64)', ret):
        return '{ return 0; }'
    if ret.endswith('&'): return '{ return *(%s *)0; }' % ret[:-1].strip()
    return '{ return *(%s *)0; }' % ret
DEM = re.compile(r'"(?:public|protected|private): (virtual )?(?:(.*?) )?__thiscall ((?:\w+::)+~?\w+)\((.*?)\)(?: const)?"')
mine = set(os.path.basename(p)[:-4] for p in out)
# S3: a file that passed with `--as src/T.cpp` REPLACES T (the worker's try.py linked the whole exe without T); keeping
# both gives LNK2005 that linkfix cannot always resolve. T moves to model_eval/work/replaced/<run>/; the full build of the
# post still checks every old function T defined.
import shutil
for f in sorted(files):
    t = asof.get(f, '')
    if not t or not os.path.exists(os.path.join(M, t)) or t in out: continue
    dst = os.path.join(U9E, 'model_eval', 'work', 'replaced', rid); os.makedirs(dst, exist_ok=True)
    shutil.move(os.path.join(M, t), os.path.join(dst, os.path.basename(t)))
    print(f"  replaced {t}: {f} passed as it (old copy in model_eval/work/replaced/{rid}/)")
first = next(p for p in sorted(out) if p != stubp) if len(out) > 1 else stubp
for rnd in range(3):
    res = try_(first)
    errs = [l for l in res.splitlines() if 'LNK2005' in l or 'LNK2001' in l]
    if not errs: break
    changed = False
    for l in errs:
        cm = re.search(r'LNK2001: unresolved external symbol _(\w+)\s*$', l)
        if cm:                                  # extern "C" char array the worker defined off-file
            nm = cm.group(1)
            if re.search(r'extern\s+"C"\s+const\s+char\s+' + nm + r'\s*\[\s*\]', fix(hdr)) and f' {nm}[' not in out[stubp]:
                add_cls_include()
                out[stubp] += f'extern "C" const char {nm}[] = "{nm}";\n'; changed = True
            continue
        fm = re.search(r'LNK2001: unresolved external symbol "([\w ]+?[ *&]*) ?(__cdecl|__stdcall|__fastcall) (\w+)\((.*)\)" \(', l)
        if fm:                                  # free function: try.py auto-stubs it for workers, build.py does not (Z19a)
            ret, cc, nm, args = fm.groups()
            ro = re.match(r'\s*(?:\S*[/\\])?(\w+)\.obj', l)
            if ro and ro.group(1) not in mine:  # another area's object (P5: A9a/A9d/A9l symbols went into A8b's stubs)
                print(f"  link: unresolved {nm} is referenced by {ro.group(1)}, not this area: not stubbed here"); continue
            if not re.search(r'(?<![\w:])' + nm + r'\s*\([^;]*\{', out[stubp]):
                add_cls_include()
                body = _sbody(ret)
                out[stubp] += f"{ret} {cc} {nm}({'' if args == 'void' else args}) {body}\n"; changed = True
            continue
        m = DEM.search(l)
        if not m: continue
        _, ret, name, args = m.groups()
        if 'LNK2005' in l:
            objs = re.findall(r'(\w+)\.obj', l)
            if all(o in mine for o in objs):
                dedupe(); changed = True
        else:                                   # unresolved member: empty stub (calls map through rows)
            owner = name.rsplit('::', 1)[0].split('::')[-1]
            if not any(re.search(r'\b(?:struct|class)\s+' + re.escape(owner) + r'\b', open(os.path.join(M, 'include', 'cls', h)).read())
                       for h in [cls + '.h'] + extra_h if os.path.exists(os.path.join(M, 'include', 'cls', h))):
                print(f"  link: unresolved {name} belongs to no class of {cls}'s headers: not stubbed here"); continue   # Z15b got Z15a's slots
            nz = lambda x: re.sub(r'\b(struct|class)\b|\s', '', x)
            have = {nz(m2.group(1)) for m2 in re.finditer(r'(?<![\w:])' + re.escape(name) + r'\(([^)]*)\)', out[stubp])}
            if not any(n[0] == name for t in out.values() for _, _, n in defs(t)) and \
                    nz('' if args == 'void' else args) not in have:   # overloads count separately (A6e, A6g: copy ctor hid the (float,float,float) one)
                a = '' if args == 'void' else ', '.join(f'{x.strip()}' for x in args.split(','))
                body = _sbody(ret)
                add_cls_include()   # only when generated stubs need the class
                out[stubp] += f'{(ret + " ") if ret else ""}{name}({a}) {body}\n'; changed = True
    if not changed: break
    write()
for p in sorted(x for x in out if x != stubp):
    res = try_(p)
    v = [l for l in res.splitlines() if l.startswith(('PASS', 'FAIL', 'COMPILE', 'LINK', 'no manifest'))]
    print(f"  {p}: {sum(l.startswith('PASS') for l in v)} PASS; " + ' | '.join(l[:150] for l in v if not l.startswith('PASS'))[:900])
