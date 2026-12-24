"""ev.py: many source variants of one function, ranked (run from a match_eval_* folder, about 1 s per variant, 2 at a time).

  from ev import ev, bodies                              (sys.path.insert(0,'../c2trace'))
  ev('4F3CE0', 'scratch/x.cpp', {'name': [(old, new), ..], ..}, show='best')     text replacement: every old must occur; the first
                                                         occurrence is replaced, all of them with (old, new, 'all')
  bodies('4F3CE0', prologue, {'name': 'void f@F@(..) {..}', ..})   one compile for all: @F@ becomes a number, so the names differ
                                                         (fast, but later copies have other symbol numbers: confirm the best with ev)
  python ev.py HEX FILE.cpp VARIANTS.txt [--show NAME|best|all] [--calls]        blocks: `== name`, old text, `=>`, new text (`=>` pairs repeat after `--`)

Columns: differing instructions; the same with registers and stack offsets hidden (0 = only a register or slot question); operand
faults (wrong number, literal or branch: operands.py); name. calls=True adds the list of calls (inline budget: what is still inlined).
Both return [(diff, hidden diff, faults, name, cmp result)], best first."""
import sys,os,re,difflib
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import quick as Q,variants as V,rowpick as R,operands as OP
from concurrent.futures import ThreadPoolExecutor
def hide(x):
    x=re.sub(r'\b(e?[abcd]x|[abcd][hl]|e?[sd]i|e?bp)\b',lambda m:'R' if len(m[1])==3 else 'r8' if m[1][1] in 'hl' else 'r16',x)
    return re.sub(r'esp( \+ (0x[0-9a-f]+|\d+))?\]','esp+N]',x)
def nd(m): return sum(max(b-a,d-c) for g,a,b,c,d in m.get_opcodes() if g!='equal')
def hidden(A,B): return nd(difflib.SequenceMatcher(None,[hide(x) for x in A],[hide(x) for x in B],autojunk=False))
def disp(q,ctx=2):
    A,B,m=q[3:6]
    for g,a,b,c,d in m.get_opcodes():
        if g=='equal': z=A[a:b]; print('\n'.join('      '+x for x in (z if len(z)<=2*ctx+1 else z[:ctx]+['..']+z[-ctx:])))
        else: print('\n'.join(['   - #%d %s'%(a+k,x) for k,x in enumerate(A[a:b])]+['   +     %s'%x for x in B[c:d]]))
def _comp(txt,f,tag):
    src=os.path.join(os.path.dirname(os.path.abspath(f)),'_ev_%d_%s.cpp'%(os.getpid(),tag)); ob=src[:-4]+'.obj'; open(src,'w').write(txt)
    try: r=Q.comp(src,ob,R.flags(src,orig=f))
    finally: os.remove(src)
    return (None if r.returncode or not os.path.exists(ob) else ob),' '.join(l.split(') :')[-1] for l in r.stdout.splitlines() if 'error' in l)[:200]
def _score(h,size,O,ob,k,c):
    q=V.cmp(O,c); F=OP.check(h,size,ob,k,*q[3:6])[0]; return q[0],hidden(q[3],q[4]),len(F),q,F
def _prep(h,f):
    h=h.upper().lstrip('0'); size=Q.size_of(h)
    if not size: sys.exit('no function starts at '+h)
    V.add_rows(R.rowfiles(f)); V._rows(); return h,size,V.orig(h,size)
def _report(res,show,calls,top):
    res.sort(key=lambda r:(r[0],r[2],r[1]))
    for r in res[:top]: print('%4d %4d %3d  %s%s'%(r[0],r[1],r[2],r[3],'   calls: '+' '.join(x.split()[-1].replace('0x','') for x in r[4][4] if x.startswith('call')) if calls else ''))
    for r in res:
        if show in ('all',r[3]) or show=='best' and r is res[0]:
            if r[0] or r[2]: print('== '+r[3]); disp(r[4]); print('\n'.join('   '+x[1] for x in r[5]))
    return res
def ev(h,f,vs,show='best',calls=False,top=40):
    h,size,O=_prep(h,f); base=open(f,errors='surrogateescape').read()
    def one(z):
        i,(n,ed)=z; s=base
        for e in ed:
            if e[0] not in s: return n,'text not found: '+e[0][:70]
            s=s.replace(e[0],e[1]) if len(e)>2 else s.replace(e[0],e[1],1)
        ob,er=_comp(s,f,i)
        if not ob: return n,'compile error '+er
        try:
            pool,note=R.pick(int(h,16),size,V.obj(ob),f); b=R.best(O,pool,V.cmp)
            if not b: return n,'function not in the object'
            a=_score(h,size,O,ob,b[1],b[2]); return a[:3]+(n,a[3],a[4])
        finally: os.remove(ob)
    with ThreadPoolExecutor(2) as ex: res=list(ex.map(one,enumerate({'(base)':[],**vs}.items())))
    for r in res:
        if len(r)==2: print('  ?? %s: %s'%r)
    return _report([r for r in res if len(r)>2],show,calls,top)
def bodies(h,pre,bs,show='best',calls=False,top=40,f='scratch/x.cpp'):
    h,size,O=_prep(h,f); N=list(bs); ob,er=_comp(pre+'\n'+'\n'.join(bs[n].replace('@F@','zz%dz'%i) for i,n in enumerate(N)),f,'b')
    if not ob: print('compile error',er); return []
    res=[]
    for k,c in V.obj(ob).items():
        m=re.search(r'zz(\d+)z',k)
        if m and k[0]!='$': a=_score(h,size,O,ob,k,c); res.append(a[:3]+(N[int(m[1])],a[3],a[4]))
    os.remove(ob); return _report(res,show,calls,top)
def parse(p):
    vs={}
    for b in re.split(r'(?m)^== *',open(p).read())[1:]:
        n,_,t=b.partition('\n'); ed=[]
        for q in re.split(r'(?m)^--\n',t):
            o,s,w=q.partition('\n=>\n')
            if not s: sys.exit('%s: no line `=>` in block %s'%(p,n))
            ed.append((o,w.rstrip('\n')))
        vs[n.strip()]=ed
    return vs
if __name__=='__main__':
    sh=sys.argv[sys.argv.index('--show')+1] if '--show' in sys.argv else 'best'; a=[x for i,x in enumerate(sys.argv[1:],1) if x[:2]!='--' and sys.argv[i-1]!='--show']
    if len(a)!=3: sys.exit(__doc__)
    ev(a[0],a[1],parse(a[2]),sh,'--calls' in sys.argv)
