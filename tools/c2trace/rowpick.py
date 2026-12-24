"""rowpick.py: one answer to "which function in this object is the row, and which flags compile it" (review Dec 15, T11).

quick, sortmiss, classify, tbatch, oasweep, tails, batch and variants use it, so the same source gives the same answer.

  flags(src, extra=None, orig=None)  vc5.flags_for(src) (base + PER_FILE_FLAGS + the file's // vc5flags: marker)
                                      + extra, de-duplicated. orig: the file a copy was made from; its basename
                                      keys PER_FILE_FLAGS and its marker is read too (copies lost both before).
  rowfiles(src)                       .tsv row files that may name the row: SRC.tsv, other .tsv next to it,
                                      the worker folder's scratch/HEX.tsv files, then match/manifest.tsv.
  rowsym(va, src)                     the func row's candidate symbol for va (first row file that has one).
  pick(va, size, fs, src=None, want=None) -> (pool, note)
                                      fs = variants.obj(...). Order: env QFN / want (part of the name) >
                                      the row's symbol > a function named after the address > functions at
                                      least half the original's size > all. note says when the choice was a guess.
  best(o, pool, cmp)                  the (diff, name, code, cmp result) with the fewest differences.
"""
import os, re, sys
H = os.path.dirname(os.path.abspath(__file__)); M = os.path.normpath(H + '/../match')
sys.path.insert(0, M)
import vc5

MANIFEST = os.path.join(M, 'manifest.tsv')


def flags(src, extra=None, orig=None):
    fl = list(vc5.flags_for(os.path.abspath(src), extra))
    if orig:
        fl += vc5.PER_FILE_FLAGS.get(os.path.basename(orig), []) + vc5._marker_flags(os.path.abspath(orig))
    return list(dict.fromkeys(fl))


def _worker_folder(src):
    p = os.path.abspath(src); i = p.rfind('/scratch/')
    return p[:i] if i >= 0 else None


def rowfiles(src):
    out = []
    if src:
        d = os.path.dirname(os.path.abspath(src)); st = os.path.splitext(os.path.abspath(src))[0] + '.tsv'
        if os.path.exists(st): out.append(st)
        try: out += [os.path.join(d, q) for q in sorted(os.listdir(d)) if q.endswith('.tsv')]
        except OSError: pass
        w = _worker_folder(src)
        if w and os.path.isdir(w + '/scratch'):
            out += [os.path.join(w, 'scratch', q) for q in sorted(os.listdir(w + '/scratch')) if q.endswith('.tsv')]
    out.append(MANIFEST)
    return list(dict.fromkeys(out))


def rowsym(va, src=None):
    va = va if isinstance(va, int) else int(str(va), 16)
    for f in rowfiles(src):
        try:
            for l in open(f, errors='replace'):
                c = l.rstrip('\n').split('\t')
                if len(c) > 4 and c[0] == 'func':
                    try:
                        if int(c[2], 16) == va: return c[4].split(' ')[0]
                    except ValueError: pass
        except OSError: pass
    return None


def _same(k, s):
    return k == s or k.lstrip('_') == s.lstrip('_')


def pick(va, size, fs, src=None, want=None):
    va = va if isinstance(va, int) else int(str(va), 16)
    want = want or os.environ.get('QFN')
    if want:
        p = {k: c for k, c in fs.items() if want in k}
        if p: return p, ''
    rs = rowsym(va, src)
    p = {k: c for k, c in fs.items() if rs and _same(k, rs)}
    if p: return p, ''
    h = '%x' % va
    p = {k: c for k, c in fs.items() if h in k.lower()}
    if p: return p, ''
    big = {k: c for k, c in fs.items() if len(c) * 2 >= size} or dict(fs)
    note = '' if len(big) <= 1 else 'picked the closest of %d functions in the file; set QFN=<part of the name> or add a func row to be sure' % len(big)
    return big, note


def best(o, pool, cmp):
    b = None
    for k, c in pool.items():
        try: d = cmp(o, c)
        except ValueError: continue
        if b is None or d[0] < b[0]: b = (d[0], k, c, d)
    return b
