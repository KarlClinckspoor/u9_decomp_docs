# twin_class.py HEADER CLASS SRC.cpp HEADHEX [edits.json] [--method NAME]: make a famgen template for
# one method of a matched class: the class header inlined with CLASS renamed K<HEADHEX>, then the
# method body. famgen replaces HEADHEX per member, so each twin gets its own class name (and method
# name when it contains HEADHEX). --method finds the body by name (vf014, s3F: no hex in the name);
# without it the method name must contain HEADHEX.
import sys, re, json
a = sys.argv[1:]
meth = None
if '--method' in a:
    k = a.index('--method'); meth = a[k + 1]; del a[k:k + 2]
hdr, cls, srcf, h = a[:4]
edits = json.loads(a[4]) if len(a) > 4 else []
H = open(hdr).read().replace(cls, 'K' + h)
src = open(srcf).read()
name = re.escape(meth) if meth else r'\w*' + h
m = re.search(r'^[^\n;{}]*\b' + cls + r'::' + name + r'\([^)]*\)[^{;]*\{', src, re.M | re.I)
if not m: sys.exit(f"no body of {cls}::{meth or '*' + h} in {srcf}")
i = m.start(); depth = 0; j = m.end() - 1
while True:
    c = src[j]; depth += (c == '{') - (c == '}'); j += 1
    if depth == 0: break
body = src[i:j].replace(cls + '::', 'K' + h + '::')
for a, b in edits: assert a in body, a; body = body.replace(a, b, 1)
k = src.index('#include "cls/' + cls + '.h"'); pre = src[src.index('\n', k) + 1:]
pre = pre[:re.search(r'^[^\n]*\b' + cls + '::', pre, re.M).start()]
pre = pre.replace(cls, 'K' + h)
print('#define FAMIMM(off, v, s, w) (v)\n' + H + '\n' + pre + body)
