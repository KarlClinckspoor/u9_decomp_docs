#!/usr/bin/env python3
"""autostub.py: a self-contained placeholder file from the linker's demangled names (2026-12-22, O2g).
add(path, [LNK2001 lines]) keeps the signatures as `//@ ...` lines in the file and writes minimal types for them: every type
forward declared, every class with only the methods needed, every other type used by value as { int _; }, then empty bodies.
No header, so nothing clashes and no type is missing."""
import os, re
RAW = re.compile(r'LNK2001: unresolved external symbol "([^"]*\([^"]*)" \(\?')
SIG = re.compile(r'(?:(public|protected|private): )?(virtual |static )?(?:(.*?) )?\s*(__thiscall|__cdecl|__stdcall|__fastcall) ((?:\w+::)?(?:~?\w+|operator\S+?))\((.*)\)( ?const)?$')
KT = re.compile(r'\b(struct|class|union) (\w+)')
def parse(s):
    m = SIG.match(s.strip())
    if not m or '(' in m[6] or (m[3] and '(' in m[3]) or 'enum ' in s: return None
    c, _, n = m[5].rpartition('::')
    return dict(acc=m[1], kind=(m[2] or '').strip(), ret=(m[3] or '').strip(), cc=m[4], cls=c, name=n, par='' if m[6].strip() == 'void' else m[6], const=bool(m[7]))
def ok(line):
    m = RAW.search(line); return m[1] if m and parse(m[1]) else None
def text(sigs):
    P = [parse(s) for s in sigs]; key = {}; full = set()
    for s in sigs:
        for k, n in KT.findall(s): key.setdefault(n, k)
    for p in P:
        if p['cls']: key.setdefault(p['cls'], 'struct'); full.add(p['cls'])
        for t in [p['ret']] + p['par'].split(','):
            m = KT.search(t)
            if m and not re.search(r'[*&]', t): full.add(m[2])
    def decl(p, q):
        cc = '' if p['cc'] == '__thiscall' or (p['kind'] == 'static' and p['cc'] == '__cdecl') else p['cc'] + ' '
        r = p['ret'] + ' ' if p['ret'] else ''
        return f"{r}{cc}{q}{p['name']}({p['par']}){' const' if p['const'] else ''}"
    o = ['/* placeholders built from the linker\'s names (autostub.py); types are minimal on purpose */'] + ['//@ ' + s for s in sigs]
    o += [f'{k} {n};' for n, k in sorted(key.items())]
    for n in sorted(full):
        o.append(f'{key[n]} {n} {{ public: int _;')
        o += [f"  {p['acc'] or 'public'}: {p['kind'] + ' ' if p['kind'] else ''}{decl(p, '')};" for p in P if p['cls'] == n]
        o.append('};')
    for p in P:
        r = p['ret']
        if r in ('', 'void'): b = '{}'
        elif r.endswith('&'): b = '{ return *(%s *)0; }' % r[:-1].strip()
        else: b = '{ return *(%s *)0; }' % r
        o.append(f"{decl(p, p['cls'] + '::' if p['cls'] else '')} {b}")
    return '\n'.join(o) + '\n'
def add(path, sigs):
    old = [l[4:].rstrip('\n') for l in open(path) if l.startswith('//@ ')] if os.path.exists(path) else []
    new = [s for s in dict.fromkeys(sigs) if s not in old]
    if new: open(path, 'w').write(text(old + new))
    return len(new)
