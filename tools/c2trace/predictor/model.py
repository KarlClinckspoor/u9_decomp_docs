"""model.py -- declaration-count model for VC5 (MSVC5 SP3 /O2 /GX) operand-order / [base+index] decisions.

MODEL (fitted on the data in res/, see truth.csv):
  1. Every declaration before a function adds a fixed number of "units" U (a symbol counter; name length does not matter,
     data members cost 0).  COST below.
  2. Each order decision in a function is a periodic function of U:  label = PATTERN[(U - U0) mod P],
     P a power of two (seen: 8, 16, 64, 512).  For almost all decisions the pattern is two half windows
     (P/2 one way, P/2 the other), i.e. a single bit of (U - U0):  bit log2(P/2).
     Exception seen: the byte-load comparator (cmp_b0d, = 532300) has period 8 with pattern ABABAAAB.
  3. P and U0 belong to the decision inside the function, not to the file: they must be measured once
     (probe set below), after which any declaration edit before the function is predicted from COST.
     Edits inside the function shift U0 by amounts that depend on the decision (see INFUNC).
There is NO single 4096-period model: periods differ per decision (8/16/64/512 units).  If a unit were an
8-byte record, P=512 would be exactly 4 KB, which is probably where the "about 4 KB" impression came from.

usage:  python3 model.py fit          -> fit report over res/*.json, writes truth.csv
        python3 model.py units FILE.cpp [LINE]  -> heuristic unit count of the declarations before LINE (or the last function)
        python3 model.py probe        -> prints the cheap probe pad set
"""
import json, os, re, sys, glob, math
W = 'work'

# ---- 1. cost per declaration (units), measured with the period-16 case ll_add and checked on period-512 / period-8 cases
COST = {
    'typedef': 1,          # typedef int x;           (typedef int a, b; = 2: one per declarator)
    'typedefL': 1,         # same with a 60-char name: name length is free
    'extern': 1,           # extern int x;  int G; int G = 5;  (one per declarator)
    'proto': 1,            # void f();  +1 per parameter: void f(int,int,int); = 4.  extern "C" void f(); = 1
    'struct': 7,           # struct S {};  (also union, struct with data members only: data members cost 0)
    'structfn': 8,         # struct S { void f(); };  = 7 + 1 + nparams per member function
    'enumc': 2,            # enum E { e0 };  = 1 + number of enumerators
    'define': 0,           # #define: preprocessor only
    'fwd': 1,              # struct S;  class C;
}
COST_NOTES = """
struct S { void m(int,int); }        10  (7 + 1 + 2 params)
struct S { int a; }; S gS;           8   (7 + 1 object)
struct S {}; struct D : S {};        14  (7 each)
struct S { struct I { int a; } i; }  14  (nested struct 7)
struct S { static int s; }           8   (static data member 1)
struct S { S(); }                    7   (user default ctor replaces the implicit one)
struct S { S(const S &); }           6   (user copy ctor: no implicit default ctor)
struct S { S &operator=(const S&); } 7
struct S { ~S(); }                   11  (user dtor +4: deleting-dtor helpers)
struct S { virtual void m(); }       9   (+1 fn, +1 vftable)
typedef struct { int a; } TS;        8   (anonymous struct 7 + typedef 1)
function definition                  2 + nparams + nlocals (+1 extra for the FIRST definition in the file)
   int h0() {..} = 3 (first) / 2 (later);  int h0(int q) {..} = 4 (first) / 3 (later)
   prototype then definition of the same function: proto (1+np) + definition (1 + np + nl, +1 if first)
   inline / static definitions cost the same; an inlined call adds 0; a float constant adds 0;
   a string literal +1; a static local +2; a member function definition = (1 + np + nl, +1 if first).
"""
# edits INSIDE the measured function (shift of the flip point in units; U0 moves by -shift)
INFUNC = {
    # boundary shifts measured for edits INSIDE the measured function / its own class (units; boundary moves down by this much)
    'll_add  (two loads from param p)':  'param before p +1, param after p 0, extra local 0, extra statement 0 -> key = symbol number of p',
    'mp_add  (this->m + param b)':       'extra param before OR after b +2 (+1 in the in-class prototype, +1 in the definition), extra local 0, '
                                         'statement 0, long names 0 -> key = symbol number of this (numbered after the explicit params, before locals)',
    'cmp_b0d (byte loads from a, b)':    'param after a,b 0; a param before or between a and b gives a DIFFERENT 8-pattern (not a shift): '
                                         'the decision uses both symbol numbers, re-probe after such an edit',
    'rule of thumb':                     'the decision depends on the symbol number of the base pointer of the memory operand(s); edits that add '
                                         'symbols before that pointer shift it, edits after it do not',
}

# ---- 2. per-case fitted decisions: P, U0, pattern (pattern[i] = label at U = U0 + i mod P). Filled by fit().
def load(case):
    p = W + '/res/%s.json' % case
    return json.load(open(p)) if os.path.exists(p) else {}

def series(case, kind):
    """{count: sig} for one decl kind"""
    R = load(case); out = {}
    for k, v in R.items():
        kk, n = k.rsplit(':', 1)
        if kk == kind: out[int(n)] = v
    return out

FAMILY_P = {'mp_add': 512, 'bi_vol2': 512, 'll_xor': 512, 'x_fmulm': 512, 'mp_imul': 512, 'mp_and': 512, 'll_add': 16}
def family(case):
    for k, P in FAMILY_P.items():
        if case == k or case.startswith(k + '_'): return P
    return None

def fit_case(case):
    """2-parameter half-window model fitted on the typedef series:
         label = L0 if (U - U0) mod P < P/2 else L1   (P power of two, U0 in [0,P))
       if that leaves misses and P <= 16, a full pattern of length P is used (cmp_b0d).
       returns (P, pattern dict residue->sig, in-sample hits)"""
    s = series(case, 'typedef')
    if not s: return None
    labs = sorted(set(s.values()))
    if len(labs) == 1: return (1, {0: labs[0]}, len(s))
    fam = family(case)
    best = None
    for P in ([fam] if fam else [4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048]):
        h = P // 2
        for U0 in range(P):
            for L0, L1 in ((labs[0], labs[1]), (labs[1], labs[0])):
                ok = sum(1 for n, g in s.items() if g == (L0 if (n - U0) % P < h else L1))
                if best is None or ok > best[2]:
                    best = (P, {r: (L0 if (r - U0) % P < h else L1) for r in range(P)}, ok, U0)
    if best[2] < len(s):
        for P in (8, 16):
            votes = {}
            for n, g in s.items(): votes.setdefault(n % P, {}).setdefault(g, 0); votes[n % P][g] += 1
            if len(votes) == P:
                pat = {r: max(v, key=v.get) for r, v in votes.items()}
                ok = sum(1 for n, g in s.items() if pat[n % P] == g)
                if ok > best[2]: best = (P, pat, ok, None)
    return best[:3]

def predict(fitres, U):
    P, pat, _ = fitres
    r = U % P
    if r in pat: return pat[r]
    # unseen residue (coarse data): nearest seen residue on the circle
    d = min(pat, key=lambda q: min((q - r) % P, (r - q) % P)); return pat[d]

def fit_report(write_csv=True):
    rows = []; summary = []
    cases = sorted(os.path.basename(p)[:-5] for p in glob.glob(W + '/res/*.json')
                   if not p.endswith('.var.json') and not os.path.basename(p).startswith('real_'))
    for c in cases:
        R = load(c); f = fit_case(c)
        if f is None: continue
        sigs = {}
        for k, g in sorted(R.items(), key=lambda kv: (kv[0].rsplit(':', 1)[0], int(kv[0].rsplit(':', 1)[1]))):
            if g not in sigs: sigs[g] = 'AB?CDEFG'[len(sigs)] if len(sigs) < 2 else 'X%d' % len(sigs)
        for kind in sorted({k.rsplit(':', 1)[0] for k in R}):
            s = series(c, kind); cost = COST.get(kind.split('@')[0])
            ok = n = 0
            for cnt, g in sorted(s.items()):
                pr = predict(f, cost * cnt) if cost is not None and f[0] > 1 else (f[1][0] if f[0] == 1 else None)
                good = None if pr is None else (pr == g)
                rows.append((c, kind, cnt, cost * cnt if cost is not None else '', sigs[g], '' if pr is None else sigs.get(pr, pr), good))
                if good is not None: n += 1; ok += good
            summary.append((c, kind + ('' if kind != 'typedef' else ' (fit)'), f[0], len(s), ok, n))
    # real cases
    for p in sorted(glob.glob(W + '/res/real_*.json')):
        d = json.load(open(p)); tag = os.path.basename(p)[5:-5]; kind = tag.rsplit('_', 1)[1]
        for cnt, r in sorted(((int(k), v) for k, v in d.items())):
            lab = 'IDENTICAL' if r.startswith('IDENT') else (r.split()[0] + '_diffs' if r[:1].isdigit() else 'ERR')
            pr = REAL_MODEL.get(tag.rsplit('_', 1)[0])
            pl = pr(COST[kind] * cnt) if pr else ''
            good = '' if not pr else ((pl == 'IDENTICAL') == (lab == 'IDENTICAL'))
            rows.append((tag.rsplit('_', 1)[0], kind, cnt, COST[kind] * cnt, lab, pl, good))
    if write_csv:
        with open(W + '/truth.csv', 'w') as fo:
            fo.write('case,decl_kind,count,units,observed,predicted,match\n')
            for r in rows: fo.write(','.join(str(x) for x in r) + '\n')
    return summary, rows

# real cases: windows in units (typedef = 1 unit), fitted from res/real_*.json
def _win(P, lo, hi):
    return lambda U: 'IDENTICAL' if lo <= ((U - lo) % P) + lo <= hi else 'diff'
REAL_MODEL = {
    # 539C90: IDENTICAL for U in [89, 344] mod 512
    'A8b_539C90-best': lambda U: 'IDENTICAL' if (U - 89) % 512 < 256 else 'diff',
    # 4AAC30: IDENTICAL for U in [9, 40] mod 64
    'A3i_4AAC30-ptd9': lambda U: 'IDENTICAL' if (U - 9) % 64 < 32 else 'diff',
    # 532300 comparator: IDENTICAL when U mod 8 in {1,3,7}
    'A4d_532300-n0p1': lambda U: 'IDENTICAL' if U % 8 in (1, 3, 7) else 'diff',
    # 5AF190: IDENTICAL for U in [148, 403] mod 512 (units counted from the file's own declarations removed)
    'A8c_5AF190-best': lambda U: 'IDENTICAL' if (U - 148) % 512 < 256 else 'diff',
    # 4E8730: two decisions that are monotone thresholds (no period seen up to the sweep end): IDENTICAL iff U >= 164
    'A8a_4E8730-best': lambda U: 'IDENTICAL' if U >= 164 else 'diff',
}

PROBE = [0, 1, 2, 3, 4, 5, 6, 7, 8, 16, 32, 48, 96, 128, 256, 384]
PROBE_NOTE = """Probe pads (extra units added before the function): 0-8 cover P=8 (incl. the ABABAAAB pattern) and P=16, +16/32/48 cover
P=32 and P=64, +96/128 cover P=128 and P=256, +256/384 cover P=512 (every half window then contains at least one probe).
16 compiles instead of a 0-600 sweep.  A decision that never flips in the probe set is either fixed or a monotone threshold
(4E8730 type, see report); then sweep upward in steps of 16-64.
For several decisions in one function, note which probes fix which difference, then pick U in the intersection of the windows
(every window is a run of P/2 consecutive units, so the intersection is computed exactly once each decision's U0 is known
to within the probe step; refine the edges with a bisection of ~log2(step) compiles)."""

# ---- heuristic unit counter for a .cpp (top level only; good enough for the usual pad/struct/prototype headers)
def opened_headers(path, text=None, upto_line=None, seen=None):
    """Distinct quoted headers a file opens (nested ones included; include guards / #pragma once mean a
    header counts once). Rule 196: each adds +1 to the declaration count, no +1 for the return to the .cpp."""
    import os
    seen = set() if seen is None else seen
    if text is None:
        try: text = open(path, errors='replace').read()
        except OSError: return seen
    L = text.split('\n')
    if upto_line: L = L[:upto_line - 1]
    d = os.path.dirname(os.path.abspath(path))
    dirs = [d, os.path.join(d, '..', 'include'), os.path.join(d, 'include')]
    for l in L:
        m = re.match(r'\s*#\s*include\s*"([^"]+)"', l)
        if not m: continue
        for x in dirs:
            h = os.path.normpath(os.path.join(x, m.group(1)))
            if os.path.isfile(h):
                if h.lower() not in seen:
                    seen.add(h.lower()); opened_headers(h, seen=seen)
                break
    return seen

def units(text, upto_line=None, path=None):
    """Declaration units before upto_line. With path, quoted #includes count +1 per distinct header opened
    (rule 196) — the declarations inside the headers are NOT counted here."""
    hdr = len(opened_headers(path, text, upto_line)) if path else 0
    L = text.split('\n')
    if upto_line: L = L[:upto_line - 1]
    src = '\n'.join(l for l in L if not l.lstrip().startswith('#'))
    src = re.sub(r'//[^\n]*', '', src); src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    src = re.sub(r'"(\\.|[^"\\])*"', ' __STR__ ', src)
    u = hdr; first_def = True; i = 0; n = len(src); declared = set()
    def nparams(sig):
        m = re.search(r'\(([^()]*)\)\s*(const)?\s*$', sig.strip())
        if not m: return 0
        p = m.group(1).strip()
        return 0 if p in ('', 'void') else p.count(',') + 1
    # split into top-level statements / bodies
    depth = 0; start = 0; stmts = []
    for j, ch in enumerate(src):
        if ch == '{': depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                k = j + 1
                while k < n and src[k] in ' \t\r\n': k += 1
                if k < n and src[k] == ';': continue   # struct ...{}; handled at ';'
                if re.match(r'\s*(typedef|struct|class|union|enum)\b', src[start:j]) and '(' not in src[start:src.index('{', start)]: continue
                stmts.append(src[start:j + 1]); start = j + 1
        elif ch == ';' and depth == 0:
            stmts.append(src[start:j + 1]); start = j + 1
    def struct_cost(body):
        c = 7
        mt = re.match(r'\s*(?:typedef\s+)?(?:struct|class|union)\s+(\w+)', body); tag = mt.group(1) if mt else None
        inner = body[body.index('{') + 1: body.rindex('}')]
        # nested structs
        for m in re.finditer(r'\b(struct|class|union)\s+\w*\s*(:[^{;]*)?\{', inner): c += 7
        for decl in re.split(r';', re.sub(r'\{[^{}]*\}', ';', inner)):
            d = decl.strip()
            if not d or d.endswith(':'): continue
            d = re.sub(r'^(public|private|protected)\s*:\s*', '', d)
            if '(' in d and not re.match(r'^\w+\s*\*?\s*\(\s*\*', d):
                npm = nparams(d[:d.rindex(')') + 1] if ')' in d else d)
                if tag and re.match(r'^(explicit\s+|inline\s+)?' + tag + r'\s*\(', d):      # constructor
                    if npm == 0: c += 0                                  # replaces the implicit default ctor
                    elif re.search(r'const\s+' + tag + r'\s*&', d): c -= 1  # copy ctor: also drops the implicit default ctor
                    else: c += npm                                       # guess: 1 + np - implicit default ctor
                elif 'operator=' in d.replace(' ', ''): c += 0            # replaces the implicit operator=
                elif re.search(r'~\w+\s*\(', d): c += 4                   # user dtor
                else:
                    c += 1 + npm
                    if 'virtual' in d: c += 1
            elif d.startswith('static '): c += 1
        return c
    for s in stmts:
        t = s.strip()
        if not t: continue
        if t.startswith('typedef'):
            if '{' in t: u += struct_cost(t) + 1
            else: u += t[:-1].count(',') + 1
        elif re.match(r'^(struct|class|union)\s+\w+\s*;$', t): u += 1
        elif re.match(r'^(struct|class|union)\b[^{(]*\{', t):
            u += struct_cost(t)
            tail = t[t.rindex('}') + 1:].strip(' ;')
            if tail: u += tail.count(',') + 1
        elif t.startswith('enum'):
            m = re.search(r'\{(.*)\}', t, re.S); u += 1 + (len([x for x in m.group(1).split(',') if x.strip()]) if m else 0)
        elif t.endswith('}'):   # function definition
            sig = t[:t.index('{')]
            body = t[t.index('{'):]
            np_ = nparams(sig)
            fname = re.search(r'([\w:~]+)\s*\([^()]*\)\s*(const)?\s*$', sig.strip())
            fname = fname.group(1) if fname else None
            body = re.sub(r'\b(return|delete|goto|else|case|throw)\b', ';', body)
            pnames = set(re.findall(r'(\w+)\s*(?:,|\)$)', sig.strip()))
            nl = 0
            for m in re.finditer(r'(?:^|[;{(])\s*(?:const\s+|static\s+|unsigned\s+|signed\s+|register\s+)*([A-Za-z_]\w*)[\s\*&]+[A-Za-z_]\w*\s*(?:=|;|\[|,)', body):
                if m.group(1) not in pnames: nl += 1; pnames.add(m.group(1)) if False else None
            u += (1 if fname in declared else 2) + np_ + nl + (1 if first_def else 0) + body.count('__STR__') + len(re.findall(r'\bstatic\b', body))
            first_def = False; declared.add(fname)
        elif t.startswith('extern') or '(' not in t:
            # variable declarations / externs: one per declarator
            if '(' in t and t.startswith('extern'):
                u += 1 + nparams(t[:-1])
            else:
                u += re.sub(r'\[[^\]]*\]|=[^,;]*', '', t).count(',') + 1
        else:  # prototype
            u += 1 + nparams(t[:-1].rsplit(')', 1)[0] + ')')
            m = re.search(r'([\w:~]+)\s*\(', t); declared.add(m.group(1) if m else None)
    return u

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'fit'
    if cmd == 'fit':
        summary, rows = fit_report()
        tot_ok = tot_n = 0
        print('%-14s %-10s %5s %6s %8s' % ('case', 'kind', 'P', 'points', 'predicted'))
        for c, kind, P, npts, ok, n in summary:
            print('%-14s %-10s %5s %6d %5d/%-5d' % (c, kind, P, npts, ok, n)); tot_ok += ok; tot_n += n
        real = [r for r in rows if r[6] in (True, False) and r[0].startswith('A')]
        print('synthetic: %d/%d points predicted' % (tot_ok, tot_n))
        oos = [x for x in summary if not x[1].endswith('(fit)')]
        print('  of which out-of-sample (other decl kinds, cost table): %d/%d' % (sum(x[4] for x in oos), sum(x[5] for x in oos)))
        fitted = [x for x in summary if x[1].endswith('(fit)') and x[2] > 1]
        print('  in-sample typedef points of varying cases (2 params per case, or an 8-pattern): %d/%d' % (sum(x[4] for x in fitted), sum(x[5] for x in fitted)))
        for kind in ('typedef', 'struct'):
            rr = [r for r in real if r[1] == kind]
            print('  real %s sweeps: %d/%d' % (kind, sum(1 for r in rr if r[6]), len(rr)))
        print('real cases: %d/%d points predicted' % (sum(1 for r in real if r[6]), len(real)))
    elif cmd == 'units':
        t = open(sys.argv[2]).read(); print(units(t, int(sys.argv[3]) if len(sys.argv) > 3 else None, path=sys.argv[2]))
    elif cmd == 'probe':
        print(PROBE); print(PROBE_NOTE)
