"""side.py HEX..: original and our code side by side, WITH jump targets as instruction numbers, and the source"""
from tbatch import tgt
import sys,os,ctrace as t,variants as V,mcheck,capstone,difflib
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); s=mcheck.sections(mcheck.ORIG)
R={l.split('\t')[0]:l.rstrip('\n').split('\t') for l in open(t.H+'/w/sorted.tsv')}
for h in sys.argv[1:]:
    r=R[h]; n=int(r[2]); va=int(h,16); o=V.orig(h,n); c=min(V.obj(t.H+'/w/log/%s.obj'%h).values(),key=lambda c:V.cmp(o,c)[0] if any(x.startswith("ret") for x in V.norm(c,0,10**9)) else 9999); d=V.cmp(o,c)
    def lab(b,a,L):
        I=list(md.disasm(b,a)); ix={i.address:k for k,i in enumerate(I)}; out=[]
        for k,x in enumerate(L):
            if x.startswith('j') and k<len(I) and tgt(I[k].op_str) is not None: x=x.split()[0]+' ->%s'%ix.get(tgt(I[k].op_str),'?')   # T2
            out.append(x)
        return out
    A=lab(mcheck.read_bytes(mcheck.ORIG,s,va,n),va,d[3]); B=lab(bytes(c[0] if isinstance(c,tuple) else c),0,d[4])
    print('=====',h,n,'B',r[3],r[5].split('trace/../')[-1])
    for op,a,b,e,f in difflib.SequenceMatcher(None,d[3],d[4],autojunk=False).get_opcodes():
        if op=='equal': print('  %d-%d: '%(a,b-1)+' ; '.join(A[k]+('' if A[k]==B[e+k-a] else ' [%s]'%B[e+k-a].split('>')[-1]) for k in range(a,b)))
        else: print('- %d: '%a+' ; '.join(A[a:b])); print('+ %d: '%e+' ; '.join(B[e:f]))
    print(''.join(l for l in open(r[5],errors='replace') if not l.startswith(('//','#include')))[-2600:])
