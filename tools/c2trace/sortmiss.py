"""sortmiss.py [maxscore] : compile every near miss of w/inv.tsv under the tracer and name the kind of difference left -> w/sorted.tsv"""
import rowpick as R
import sys,os,re,csv,difflib,json
import ctrace as t,variants as V
from concurrent.futures import ThreadPoolExecutor
REG=r'\b(e?[abcd]x|[abcd][lh]|e?[sd]i|e?bp)\b'
W={'al':'eax','ah':'eax','ax':'eax','bl':'ebx','bh':'ebx','bx':'ebx','cl':'ecx','ch':'ecx','cx':'ecx','dl':'edx','dh':'edx','dx':'edx','si':'esi','di':'edi','bp':'ebp'}
def w(r): return W.get(r,r)
def noreg(x): return re.sub(REG,'R',x)
def noslot(x): return re.sub(r'\[(esp|ebp)( [+-] \w+)?\]','[S]',x)
def comm(x): return re.sub(r'\[([^\]]*)\]',lambda m:'['+' + '.join(sorted(m[1].split(' + ')))+']',x)
def kind(a,b):
    if len(a)==len(b):
        if a==b: return 'SAME'
        if [comm(x) for x in a]==[comm(x) for x in b]: return 'OPERAND'
        if [noslot(x) for x in a]==[noslot(x) for x in b]: return 'STACK'
        A=[noreg(comm(x)) for x in a]; B=[noreg(comm(x)) for x in b]
        if A==B or [noreg(x) for x in a]==[noreg(x) for x in b]: return 'REG'
        if [noslot(x) for x in A]==[noslot(x) for x in B]: return 'REG+STACK'
        if sorted(a)==sorted(b): return 'ORDER'
        if sorted(A)==sorted(B): return 'REG+ORDER'
    A=[noslot(noreg(comm(x))) for x in a]; B=[noslot(noreg(comm(x))) for x in b]
    m=difflib.SequenceMatcher(None,A,B,autojunk=False); n=sum(max(i2-i1,j2-j1) for g,i1,i2,j1,j2 in m.get_opcodes() if g!='equal')
    return 'CODE%d'%n
def pairs(a,b):
    c={}
    if len(a)!=len(b): return c
    for x,y in zip(a,b):
        if noreg(x)==noreg(y):
            for r,s in zip(re.findall(REG,x),re.findall(REG,y)):
                if w(r)!=w(s): k=w(r)+'>'+w(s); c[k]=c.get(k,0)+1
    return c
def sym(folder,va):
    for f in (folder+'/manifest.tsv',folder+'/scratch/%X.tsv'%va):
        try:
            for l in open(f):
                p=l.strip().split('\t')
                if p[0]=='func' and int(p[2],16)==va: return p[4].split(' ')[0]
        except OSError: pass
    return None
def one(e):
    va,score,size,src,fn,flags=int(e[0]),float(e[1]),int(e[2]),e[3],e[4],e[5]
    i=src.rfind('/match'); folder=src[:i+1]+src[i+1:].split('/')[0] if i>=0 else t.H
    log='w\\log\\%X.log'%va; obj='w\\log\\%X.obj'%va; H=t.H
    fl=R.flags(src,flags.split() if flags else [])   # T11
    zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\')
    try: r=t.cc(zp(src),zp(H+'/w/log/%X.obj'%va),fl+['/Iinclude'],log=zp(H+'/w/log/%X.log'%va),cwd=folder)
    except Exception as x: return (va,score,size,'TIMEOUT','',src,'')
    if r.returncode: return (va,score,size,'NOCOMPILE',r.stdout.strip().split('\n')[-1][:120],src,'')
    fs=V.obj(H+'/w/log/%X.obj'%va); o=V.orig('%x'%va,size)
    pool,_=R.pick(va,size,fs,src); b=R.best(o,pool,V.cmp)   # T11: same pick as quick.py
    best=b and (b[0],b[1])+b[3][3:5]
    if not best: return (va,score,size,'NOFUNC','',src,'')
    n,k,a,b=best; kd=kind(a,b)
    segs=open(H+'/w/log/%X.log'%va).read().split('FUNC\n')[1:]; names=list(fs); p=''
    if len(segs)==len(names):
        L=re.findall(r'PICK (\w+) +lr(\d+) +prio=(-?\d+) +save=-?\d+ +tie=(\d+) refs=(\d+)',segs[names.index(k)]); p=' '.join('%s=%s/%s/%s'%(x[0],x[2],x[3],x[1]) for x in L)
    else: p='?%d/%d'%(len(segs),len(names))
    return (va,score,size,kd,' '.join('%s*%d'%x for x in sorted(pairs(a,b).items(),key=lambda x:-x[1])),src,p)
if __name__=='__main__':
    mx=float(sys.argv[1]) if len(sys.argv)>1 else 120; os.makedirs(t.H+'/w/log',exist_ok=True)
    inv=[l.rstrip('\n').split('\t') for l in open(t.H+'/w/inv.tsv')]; inv=[e for e in inv if float(e[1])<=mx and e[9]=='True']
    with ThreadPoolExecutor(6) as ex: R=list(ex.map(one,inv))
    open(t.H+'/w/sorted.tsv','w').write(''.join('\t'.join('%X'%x if i==0 else str(x) for i,x in enumerate(r))+'\n' for r in R))
    import collections; c=collections.Counter(re.sub(r'CODE(\d+)',lambda m:'CODE 1-3' if int(m[1])<4 else 'CODE 4+',r[3]) for r in R); z=collections.Counter()
    for r in R: z[re.sub(r'CODE(\d+)',lambda m:'CODE 1-3' if int(m[1])<4 else 'CODE 4+',r[3])]+=r[2]
    for k,v in c.most_common(): print('%-10s %3d functions %6d B'%(k,v,z[k]))
