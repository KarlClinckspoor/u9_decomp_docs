"""jumps.py: near misses where a branch in our code goes to another place than in the original although the instructions match (the loose comparison hides this)"""
from tbatch import tgt
import ctrace as t,variants as V,mcheck,capstone,difflib
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); s=mcheck.sections(mcheck.ORIG)
def dis(b,va):
    L=list(md.disasm(b,va)); ix={i.address:k for k,i in enumerate(L)}; return L,ix
for l in open(t.H+'/w/sorted.tsv'):
    r=l.rstrip('\n').split('\t')
    if r[3] in('NOCOMPILE','TIMEOUT','NOFUNC'): continue
    h,n=r[0],int(r[2]); va=int(h,16); o=V.orig(h,n)
    try: c=min((c for c in V.obj(t.H+'/w/log/%s.obj'%h).values()),key=lambda c:V.cmp(o,c)[0])
    except Exception: continue
    A,ai=dis(mcheck.read_bytes(mcheck.ORIG,s,va,n),va); d=V.cmp(o,c)
    C=c[0] if isinstance(c,tuple) else c
    try: B,bi=dis(bytes(C),0)
    except Exception: continue
    m={}; bad=[]
    for x,y,k in difflib.SequenceMatcher(None,d[3],d[4],autojunk=False).get_matching_blocks():
        for j in range(k): m[x+j]=y+j
    for k,i in enumerate(A):
        if i.mnemonic.startswith('j') and i.op_str.startswith('0x') and k in m and m[k]<len(B):
            T=ai.get(int(i.op_str,16)); q=B[m[k]]
            if T is None or tgt(q.op_str) is None: continue   # T2: ours at base 0 prints targets < 10 in decimal
            U=bi.get(tgt(q.op_str))
            if T in m and U is not None and m[T]!=U: bad.append('@%d %s -> %d, ours -> %d'%(k,i.mnemonic,T,U))
    if bad: print(h,r[1],n,'B',r[3],' | '.join(bad[:4]))
