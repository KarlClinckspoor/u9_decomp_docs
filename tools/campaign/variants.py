"""variants.py: compare variants of one source with the original without linking (fast, approximate: addresses are masked).
from variants import V; v = V(0x4FB840, 15368, r'_\\$E1'); v.go('name', source, '/Od', '/Ox', '/Gy')   (run in match/)"""
import difflib, os, re, subprocess, sys, tempfile
sys.path.insert(0, '.'); import mcheck, vc5
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'work', 'variants'); os.makedirs(D, exist_ok=True)
def norm(x):
    x = re.sub(r'ds:0x\w+', 'M', x)
    return re.sub(r'(,|push )0x(0|[4-9a-f]\w{5}|\w{1,4})$', lambda m: m[1]+('A' if len(m[2]) > 4 or m[2] == '0' else m[2]), x)
class V:
    def __init__(s, va, size, sym): s.sym = sym; s.O = [norm(re.sub(r'\s+', ' ', i[2])) for i in mcheck.disasm(mcheck.ORIG, va, va+size)]
    def mine(s, src, fl):
        open(D+'/w.cpp', 'w').write(src); vc5.ensure_wineserver()
        r = subprocess.run(['wine', vc5.CL, '/nologo', '/c', *(fl or ['/O2']), '/GX', '/Fow.obj', 'w.cpp'], env=vc5.ENV, capture_output=True, text=True, cwd=D)
        if 'error' in r.stdout: return r.stdout[:300]
        o = subprocess.run(['objdump', '-d', '-Mintel', '--no-show-raw-insn', D+'/w.obj'], capture_output=True, text=True).stdout; R = []; on = 0
        for l in o.split('\n'):
            if m := re.match(r'\w+ <(.*)>:', l): on = re.fullmatch(s.sym, m[1])
            elif on and (m := re.match(r'\s+(\w+):\t(.*)', l)): R.append(re.sub(r'\s+', ' ', m[2]))
        while R and R[-1] == 'nop': R.pop()
        return R
    def go(s, name, src, *fl, show=0):
        C = s.mine(src, list(fl))
        if isinstance(C, str): print(name, C); return
        b = [norm(x) for x in C]; q = difflib.SequenceMatcher(None, s.O, b, False); ops = [x for x in q.get_opcodes() if x[0] != 'equal']
        print(name, len(s.O), len(C), round(q.ratio(), 4), len(ops), flush=True)
        for t, i, j, k, l in ops[:show]: print('  ', t, i, s.O[i:j][:5], '|', k, b[k:l][:5])
