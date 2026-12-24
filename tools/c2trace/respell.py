"""respell.py HEX scratch/FILE.cpp [--secs 60] [--rounds 3] [--max 90] [--only rule,rule] [--jobs 2]
Run from the RUN folder (like quick.py), no budget. Tries the known source spellings on ONE near-miss body, compiles them in batches
(about 0.3 s each) and keeps the closest; repeats from the best one. A result is written to scratch/<FILE>_rs.cpp (the original stays) and
re-checked alone; at 0 differences run try.py. Rules (rules_active.md 200-202, LESSONS 15.5-15.8):
  prodcast   a * b -> (float)(a * b), (double)(a * b)         floatbits  d = s; -> *(float *)&d = *(float *)&s;
  booltern   bool result -> ? true : false; ? 1 : 0 -> bool    retint     void free function -> returns one of its values
  newlocal   u = ..; (second life of a local) -> new local    temp       d = expr; -> { T t = expr; d = t; }
  inline1    local used once -> written in place              swapop     operands of + * == != < > swapped
  ternary    c ? a : b -> !c ? b : a                          compound   a = a + b <-> a += b, ++ forms
  declswap   neighbouring declarations swapped (or init split) stmtswap   neighbouring simple statements swapped (*)
  derefidx   a[i] <-> *(a + i)                                 idxcast    signed/unsigned index and compare casts
(*) may change the meaning: such a version is only reported when it is identical to the original (then the bytes prove it)."""
import sys, os, re, time, subprocess, shutil, collections, concurrent.futures as cf
CWD = os.getcwd(); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
KW = {'if', 'while', 'for', 'return', 'switch', 'case', 'do', 'else', 'goto', 'break', 'continue', 'sizeof', 'new', 'delete', 'default', 'this', 'const', 'unsigned', 'volatile', 'static', 'struct', 'int', 'char', 'short', 'float', 'double', 'long', 'void', 'bool', 'true', 'false'}
ID = r'[A-Za-z_]\w*'
LV = rf'(?:(?:this->)?{ID}(?:(?:->|\.){ID}|\[[^\[\];{{}}]*\])*)'                                # a plain lvalue
OP = rf'(?:{LV}(?:\([^(){{}};]*\))?|\d+\.\d*f?|\d+)'                                             # a simple operand
ID1 = lambda x: re.match(rf'(?:this->)?({ID})', x)
TY = r'(?:(?:unsigned|signed|const)\s+)*(?:int|short|char|float|double|long|bool|unsigned|[A-Z]\w*)(?:\s*\*+|\s)\s*'

def match_brace(s, i):
    d = 0; q = None
    while i < len(s):
        c = s[i]
        if q:
            if c == '\\': i += 1
            elif c == q: q = None
        elif c in '"\'': q = c
        elif s.startswith('//', i): i = s.find('\n', i); i = len(s) if i < 0 else i
        elif s.startswith('/*', i): i = s.find('*/', i) + 1
        elif c == '{': d += 1
        elif c == '}':
            d -= 1
            if d == 0: return i
        i += 1
    return -1

def body(s, sym, hx):
    """(start of header, '{', '}') of the definition of the mangled symbol in the text"""
    m = re.match(r'\?\?([01])(\w+)@@', sym or ''); names = []
    if m: names.append(rf'{m[2]}\s*::\s*{"~" if m[1] == "1" else ""}{m[2]}')
    m = re.match(r'\?(\w+)@', sym or '')
    if m: names.append(re.escape(m[1]))
    names.append(rf'\w*{hx.lower()}\w*'); names.append(rf'\w*{hx.upper()}\w*')
    for n in names:
        for m in re.finditer(rf'(?<![\w>.])(?:{ID}\s*::\s*)*{n}\s*\([^;{{}}]*\)\s*(?:const\s*)?(?::[^;{{}}]*)?\{{', s):
            e = match_brace(s, m.end() - 1)
            if e > 0: return s.rfind('\n', 0, m.start()) + 1, m.end() - 1, e
    return None

def helpers(s, w):
    """bodies of inline functions of the same file that the body calls"""
    out = []; B = s[w[1]:w[2]]
    for m in re.finditer(rf'(?m)^[^\n;{{}}#]*\binline\b[^\n;{{}}]*?({ID})\s*\([^;{{}}]*\)\s*(?:const\s*)?\{{', s):
        e = match_brace(s, m.end() - 1)
        if e > 0 and m.end() - 1 != w[1] and re.search(rf'\b{m[1]}\s*\(', B): out.append((m.start(), m.end() - 1, e))
    return out[:4]

def ok(x):                                                   # operand is not a keyword
    m = ID1(x); return not m or m[1] not in KW

def variants(s, b0, b1, b2):
    """yield (rule, note, text) ; only the function body changes (retint: also its header)"""
    B = s[b1:b2 + 1]; put = lambda t: s[:b1] + t + s[b2 + 1:]
    sub = lambda m, new: put(B[:m.start()] + new + B[m.end():])
    code = re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*', lambda m: ' ' * len(m[0]), B)       # same length, no strings or comments
    F = lambda rx: re.finditer(rx, code)
    decl = {m[2]: (m[1].strip(), m) for m in F(rf'(?<=[;{{}}(\n])\s*({TY})({ID})\s*(?==[^=]|;|\[)') if m[2] not in KW and m[1].split()[0] not in KW - {'const', 'unsigned', 'int', 'char', 'short', 'float', 'double', 'long', 'bool'}}
    for m in F(rf'(?<![\w.>*/)\]])({OP})\s*\*\s*({OP})(?!\s*[(\[.\w]|->)'):
        if ok(m[1]) and ok(m[2]):
            pre = code[:m.start()].rstrip()[-1:]
            if pre in ';{}' and re.match(rf'{ID}$', m[1]): continue               # T * name; is a declaration
            for c in ('float', 'double'): yield 'prodcast', m[0], sub(m, f'({c})({m[0]})')
            yield 'swapop', m[0], sub(m, f'{m[2]} * {m[1]}')
    for m in F(rf'(?<=[;{{}})\n])(\s*)({LV})\s*=\s*({LV})\s*;'):
        if ok(m[2]) and ok(m[3]):
            yield 'floatbits', m[0].strip(), sub(m, f'{m[1]}*(float *)&{m[2]} = *(float *)&{m[3]};')
    for m in F(rf'(?<=[;{{}})\n])(\s*)({LV})\s*=\s*([^;={{}}][^;{{}}]*);'):
        if not ok(m[2]): continue
        v = m[2]; src = B[m.start(3):m.end(3)]; t = decl.get(v, (None,))[0]
        for ty in ([t] if t else ['int', 'float']): yield 'temp', m[0].strip(), sub(m, f'{m[1]}{{ {ty} rs_t = {src}; {v} = rs_t; }}')
        if v in decl and t and '[' not in v:                                       # second life of a local
            rest = B[m.end():]; n2 = re.sub(rf'(?<![\w.>])\b{v}\b', v + '_rs', rest)
            if n2 != rest: yield 'newlocal', m[0].strip(), put(B[:m.start()] + f'{m[1]}{t} {v}_rs = {src};' + n2)
        q = re.match(rf'{re.escape(v)}\s*([-+*/|&])\s*(.+)$', src, re.S)
        if q: yield 'compound', m[0].strip(), sub(m, f'{m[1]}{v} {q[1]}= {q[2]};')
        if re.search(r'==|!=|[<>](?![<>=])|&&|\|\||^!', re.sub(r'->|<<|>>', '', src)) and '?' not in src:
            yield 'booltern', m[0].strip(), sub(m, f'{m[1]}{v} = {src} ? true : false;')
    for m in F(rf'(?<=[;{{}})\n])(\s*)({LV})\s*([-+*/|&])=\s*([^;{{}}]+);'):
        if ok(m[2]): yield 'compound', m[0].strip(), sub(m, f'{m[1]}{m[2]} = {m[2]} {m[3]} ({B[m.start(4):m.end(4)]});' if re.search(r'[-+]', m[4]) else f'{m[1]}{m[2]} = {m[2]} {m[3]} {B[m.start(4):m.end(4)]};')
    for m in F(rf'(?<=[;{{}})\n])(\s*)(?:({LV})(\+\+|--)|(\+\+|--)({LV}))\s*;'):
        v, o = m[2] or m[5], (m[3] or m[4])[0]
        yield 'compound', m[0].strip(), sub(m, f'{m[1]}{v} = {v} {o} 1;')
        yield 'compound', m[0].strip(), sub(m, f'{m[1]}{v} {o}= 1;')
    for m in F(r'\breturn\s+([^;]+);'):
        x = B[m.start(1):m.end(1)]
        if re.search(r'==|!=|[<>](?![<>=])|&&|\|\||^!', re.sub(r'->|<<|>>', '', x)) and '?' not in x:
            yield 'booltern', m[0], sub(m, f'return {x} ? true : false;'); yield 'booltern', m[0], sub(m, f'return {x} ? 1 : 0;')
            q = re.match(rf'(.+?)\s*(==|!=)\s*(\w+)$', x, re.S)
            if q: yield 'booltern', m[0], sub(m, f'{{ int rs_r = (int){q[1]}; return rs_r {q[2]} {q[3]}; }}')
        elif re.match(rf'{LV}$', x) and x not in ('0', '1', 'true', 'false', 'this'):
            yield 'booltern', m[0], sub(m, f'return {x} ? true : false;'); yield 'booltern', m[0], sub(m, f'return {x} != 0;')
        elif not re.match(r'[\w.]+$', x):
            for ty in ('int', 'float'): yield 'temp', m[0], sub(m, f'{{ {ty} rs_r = {x}; return rs_r; }}')
    for m in F(rf'(\b(?:bool|int|unsigned|char)\s+{ID}\s*=\s*)([^;?]+);'):                # declaration with a value
        x = B[m.start(2):m.end(2)]
        if re.search(r'==|!=|[<>](?![<>=])|&&|\|\||^!', re.sub(r'->|<<|>>', '', x)): yield 'booltern', m[0], sub(m, f'{m[1]}{x} ? true : false;')
    for m in F(r'(?<=[?:])\s*(\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))\s*(?=[:;)])'):          # an arm of ?:
        yield 'booltern', m[0], sub(m, f' {B[m.start(1):m.end(1)]} ? true : false ')
    for m in F(rf'\?\s*(1|true)\s*:\s*(0|false)\b'):
        yield 'booltern', m[0], sub(m, '? 1 : 0' if m[1] == 'true' else '? true : false')
    for m in F(rf'(=\s*|return\s+|\()([^?;:=(){{}}]+)\?([^?:;]+):([^?:;]+?)(?=[;)])'):
        if '&&' not in m[2] and '||' not in m[2]:
            q = re.match(r'\s*(.+?)\s*(<=|>=|==|!=|<|>)\s*(.+?)\s*$', m[2].replace('->', '\1'))
            if q:
                inv = {'<': '>=', '>': '<=', '<=': '>', '>=': '<', '==': '!=', '!=': '=='}[q[2]]
                yield 'ternary', m[0], sub(m, f'{m[1]}{q[1]} {inv} {q[3]} ? {m[4].strip()} : {m[3].strip()}'.replace('\1', '->'))
    for m in F(rf'(?<![\w.>\])*/+-])({OP})\s*(\+|==|!=|<=|>=|<|>)\s*({OP})(?!\s*[(\[.\w*/]|->)'):
        if ok(m[1]) and ok(m[3]) and not code[:m.start()].rstrip().endswith(('*', '/', '-', '+', '<', '>', ')')):
            o = {'<': '>', '>': '<', '<=': '>=', '>=': '<='}.get(m[2], m[2]); yield 'swapop', m[0], sub(m, f'{m[3]} {o} {m[1]}')
            if m[2] in ('<', '>', '<=', '>=', '==', '!='):
                yield 'idxcast', m[0], sub(m, f'(unsigned){m[1]} {m[2]} (unsigned){m[3]}'); yield 'idxcast', m[0], sub(m, f'(int){m[1]} {m[2]} (int){m[3]}')
    for m in F(rf'(?<![\w.>\]])({ID}(?:(?:->|\.){ID})*)\[([^\[\]]+)\]'):
        if ok(m[1]) and not re.search(rf'(?:{TY})$', code[max(0, m.start() - 30):m.start()] or ' ') : yield 'derefidx', m[0], sub(m, f'(*({m[1]} + {m[2]}))')
    for v, (t, dm) in decl.items():
        m = re.compile(rf'\s*=\s*([^;,]+);').match(code, dm.end()); uses = [u for u in F(rf'(?<![\w.>])\b{v}\b')]
        if m:
            x = B[m.start(1):m.end(1)]; st = dm.start(1)
            if len(uses) == 2:
                u = uses[1]
                if not re.match(r'\s*(=[^=]|\+\+|--|[-+*/|&]=)', code[u.end():]) and code[:u.start()].rstrip()[-1:] != '&':
                    yield 'inline1', v, put(B[:st] + B[m.end():u.start()] + f'({x})' + B[u.end():])
            if '&' not in t and 'const' not in t: yield 'declswap', f'split {v}', put(B[:dm.end()] + f'; {v} = {x};' + B[m.end():])
    L = B.split('\n'); simple = lambda l: re.match(r'\s*[^{}#/]+;\s*(//.*)?$', l) and not re.match(r'\s*(return|break|continue|goto|case|default|if|for|while|else|do)\b', l)
    isd = lambda l: bool(re.match(rf'\s*{TY}{ID}\s*(=[^=]|;|,|\[)', l)) and l.split()[0] != 'return'
    for i in range(len(L) - 1):
        if simple(L[i]) and simple(L[i + 1]):
            M = list(L); M[i], M[i + 1] = L[i + 1], L[i]; yield 'declswap' if isd(L[i]) and isd(L[i + 1]) and '=' not in L[i] + L[i + 1] else 'stmtswap', L[i].strip() + ' <-> ' + L[i + 1].strip(), put('\n'.join(M))
    h = s[b0:b1]; m = re.match(r'(\s*(?:extern\s+|static\s+)?)void(\s+(?:__fastcall|__stdcall|__cdecl)?\s*\w+\s*\()', h)
    if m and '::' not in h:
        P = [q.group(1) for q in re.finditer(rf'({ID})\s*(?=[,)])', h[m.end():])] + [k for k, v in decl.items() if '{' not in k]
        for v in dict.fromkeys(P):
            if v not in KW: yield 'retint', f'return {v}', s[:b0] + m[1] + 'int' + m[2] + h[m.end():] + re.sub(r'\breturn\s*;', f'return (int){v};', B[:-1]) + f'return (int){v};\n}}' + s[b2 + 1:]

JOBS = 2
RISKY = {'stmtswap', 'retint', 'idxcast', 'floatbits'}        # could change the meaning: accepted only at 0 differences, or as a step towards it

class Runner:
    def __init__(self, hx, f):
        import quick as Q, ctrace as t, ehread as E; self.Q, self.t, self.E = Q, t, E
        self.hx = hx; self.f = f; self.size = Q.size_of(hx); self.d = os.path.dirname(f) or '.'; self.n = 0
        self.fl = self.flags(f)
        self.ob = f'.try/rs_{os.getpid()}'; os.makedirs(self.ob, exist_ok=True); self.ea = E.ehmap(E.Exe(), int(hx, 16)); self.seen = {}
        self.sym = Q.rowsym(hx, f)
    @staticmethod
    def flags(f):
        import quick as Q, ctrace as t
        fl = Q.R.flags(f); return fl + [x for x in t.vc5._marker_flags(os.path.abspath(f)) if x not in fl]
    def score(self, obj):
        Q = self.Q
        try: b = Q.best(self.hx, self.size, obj, self.f)
        except Exception: return None
        if not b: return None
        n, k, c, A, _, m = b; j = max(0, Q.jumps(self.hx, self.size, c, A, _)); x = self.E.Obj(obj); eb = self.E.ehmap(x, x.fn[k]) if k in x.fn else None
        return n + j + (0 if self.E.shape(self.ea) == self.E.shape(eb) else 3), k, len(A)
    def run(self, texts):
        """score of each text (None: does not compile)"""
        out = [self.seen.get(x) for x in texts]; todo = [i for i, x in enumerate(texts) if x not in self.seen]
        def part(ix):
            names = []
            for i in ix:
                g = f'{self.d}/_rs{os.getpid()}_{self.n + i}.cpp'; open(g, 'w').write(texts[i]); names.append(g)
            try:
                subprocess.run(['wine', self.t.vc5.CL, '/nologo', '/c', *self.fl, '/Iinclude', '/Fo' + self.ob.replace('/', '\\') + '\\', *[g.replace('/', '\\') for g in names]],
                               env=self.t.vc5.ENV, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=150)
            except subprocess.TimeoutExpired: pass
            return names
        with cf.ThreadPoolExecutor(JOBS) as ex: done = list(ex.map(part, [todo[k::JOBS] for k in range(JOBS) if todo[k::JOBS]]))
        for k, names in enumerate(done):                                        # compare one after the other (shared tables)
            for i, g in zip(todo[k::JOBS], names):
                o = f'{self.ob}/{os.path.basename(g)[:-4]}.obj'; self.seen[texts[i]] = out[i] = self.score(o) if os.path.exists(o) else None
                for z in (g, o):
                    if os.path.exists(z): os.remove(z)
        self.n += len(texts)
        return out
    def close(self): shutil.rmtree(self.ob, ignore_errors=True)

def main():
    global JOBS
    a = sys.argv[1:]; val = lambda k, d: a[a.index(k) + 1] if k in a else d
    JOBS = int(val('--jobs', 2))
    secs, rounds, mx, only = float(val('--secs', 60)), int(val('--rounds', 3)), int(val('--max', 90)), set(filter(None, val('--only', '').split(',')))
    hx, f = a[0].upper().lstrip('0'), a[1]; t0 = time.time(); r = Runner(hx, f); s = open(f, errors='replace').read()
    try:
        base = r.run([s])[0]
        if not base: sys.exit(f'{hx}: does not compile or no function found')
        start = base[0]; print(f'{hx}: {start} of {base[2]} differ at the start (branches and exception map counted)')
        if start == 0: print('  IDENTICAL already: add the missing rows (autorows.py) and run try.py'); return
        pool = [(start, s, [])]; bestn = start; done = set()
        for rd in range(rounds):
            nxt = []
            for n0, txt, path in pool:
                if time.time() - t0 > secs or txt in done: break
                done.add(txt); w = body(txt, base[1], hx) or body(txt, r.sym, hx)
                if not w: sys.exit('  the body was not found in the file')
                vs = {}
                for rule, note, x in (z for ww in [w] + helpers(txt, w) for z in variants(txt, *ww)):
                    if (not only or rule in only) and x != txt: vs.setdefault(x, (rule, ' '.join(note.split())[:90]))
                by = collections.defaultdict(list)
                for x, (rule, note) in vs.items(): by[rule].append(x)
                q = []                                                          # one of each rule in turn, so that the cap hits all rules alike
                while len(q) < mx and any(by.values()):
                    for k in list(by):
                        if by[k]: q.append(by[k].pop(0))
                for i in range(0, len(q), 30):
                    if time.time() - t0 > secs: break
                    for x, sc in zip(q[i:i + 30], r.run(q[i:i + 30])):
                        if sc: nxt.append((sc[0], x, path + [vs[x]]))
                    if any(z[0] == 0 for z in nxt): break
                if any(z[0] == 0 for z in nxt): break
            nxt.sort(key=lambda z: (z[0], len(z[2])))
            imp = [z for z in nxt if z[0] < bestn] or []
            if imp: bestn = imp[0][0]
            if bestn == 0: pool = imp; break
            pool = (imp[:2] or [z for z in nxt if z[0] == bestn][:2]) + [p for p in pool if p[0] == bestn][:1]
            if not pool: break
        res = sorted([z for z in pool if z[0] < start], key=lambda z: z[0])
        if not res: print(f'  no spelling helped ({len(r.seen)} tried, {time.time() - t0:.0f} s)'); return
        n, txt, path = res[0]
        g = f[:-4] + '_rs.cpp'; open(g, 'w').write(txt); r2 = Runner(hx, g); chk = r2.run([txt + '\n'])[0]; r2.close()
        risky = [p for p in path if p[0] in RISKY]
        print(f'  best: {n} differ ({"alone: %s" % (chk and chk[0])}) in {g}; {len(r.seen)} tried, {time.time() - t0:.0f} s')
        for rule, note in path: print(f'    {rule}: {note}')
        if n and risky: print('  CHECK the meaning: ' + ', '.join(p[0] for p in risky) + ' can change what the code does; use it as a hint until it is identical')
        if n == 0 and chk and chk[0] == 0: print('  IDENTICAL instructions: now run try.py')
    finally: r.close()
if __name__ == '__main__': main()
