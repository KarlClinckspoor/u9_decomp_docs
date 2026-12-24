"""stubtypes.py: declarations a stub line needs for types that only the promoted .cpp files define (N1k List_UA, N2i Rec_4C3B90)"""
import glob, os, re
def body(name, stem):
    """the definition of struct `name` in src/cls_pk_<rid>_*.cpp for the stubs file src/cls_stubs_<rid>*.cpp"""
    rid = re.match(r'cls_stubs_([A-Za-z]\w*?)(?:_|\.|$)', os.path.basename(stem))
    if not rid: return None
    for f in sorted(glob.glob(os.path.join(os.path.dirname(stem), f'cls_pk_{rid[1].lower()}_*.cpp'))):
        t = open(f, errors='replace').read(); m = re.search(r'^(?:struct|class|union)\s+' + re.escape(name) + r'\b[^;{(]*\{', t, re.M)
        if m:
            i, d = m.end(), 1
            while i < len(t) and d: d += {'{': 1, '}': -1}.get(t[i], 0); i += 1
            j = t.index(';', i) + 1; return t[m.start():j]
    return None
def need(line, text, stem, seen=()):
    """declarations to put in front of `line`; text = what the file (with its headers) already declares"""
    out = []
    for n in dict.fromkeys(re.findall(r'\b[A-Za-z]\w*\b', line)):
        if n in seen or re.search(r'\b(?:struct|class|union)\s+' + n + r'\s*[;{:]', text + ''.join(out)): continue
        b = body(n, stem)
        if not b: continue
        full = n + '::' in line or not re.search(r'\b' + n + r'\s*(?:const\s*)?[*&]', line)
        if full: out += need(b, text + ''.join(out), stem, (*seen, n)) + [b]
        else: out.append(re.match(r'\w+', b)[0] + ' ' + n + ';')
    return out
