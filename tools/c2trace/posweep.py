"""posweep.py [HEX..]: does a near miss change when other functions stand before it in the file? (VC5 compiles the first function of a file differently)"""
import sys,os,re,ctrace as t,variants as V,sortmiss as S
from concurrent.futures import ThreadPoolExecutor
PRE={'empty':'void Zz_a(int*p){*p=1;}\n','call':'void Zz_b(int);\nvoid Zz_a(int*p){if(*p){Zz_b(*p);*p=1;}}\n',
 'big':'int Zz_b(int,int);\nint Zz_a(int*p,int n,int m){int s=0;for(int i=0;i<n;i++){if(p[i]>m)s+=Zz_b(p[i],i);else p[i]=s*m;}return s;}\n',
 'fp':'float Zz_b(float);\nfloat Zz_a(float*p,int n){float s=0;for(int i=0;i<n;i++)s+=Zz_b(p[i])*2.0f;return s;}\n'}
def one(r):
    h,size,src=r[0],int(r[2]),r[5]; i=src.rfind('/match'); folder=src[:i+1]+src[i+1:].split('/')[0] if i>=0 else t.H
    zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\'); o=V.orig(h,size); out={}; s=S.sym(folder,int(h,16)); txt=open(src,errors='surrogateescape').read()
    inc=[m.end() for m in re.finditer(r'(?m)^#(?:include|pragma)[^\n]*\n',txt)]; k=0
    ob=t.H+'/w/ps_%s.obj'%h; f=os.path.join(os.path.dirname(src),'_ps_%s.cpp'%h)
    for n,x in [('base','')]+list(PRE.items()):
        m=re.match(r'(?:\s*//[^\n]*\n)*',txt).end()
        open(f,'w',errors='surrogateescape').write(txt[:m]+x+txt[m:])
        try: q=t.cc(zp(f),zp(ob),list(dict.fromkeys(t.vc5.flags_for(src)+t.vc5.flags_for(f)))+['/Iinclude'],cwd=folder,cl=t.vc5.CL)
        except Exception: continue
        if q.returncode: continue
        fs=V.obj(ob); L=[(a,c) for a,c in fs.items() if s and a.lstrip('_')==s.lstrip('_')] or list(fs.items()); b=None
        for a,c in L:
            try: d=V.cmp(o,c)[0]
            except (ValueError,KeyError): continue
            if b is None or d<b: b=d
        out[n]=b
    for z in (ob,f):
        if os.path.exists(z): os.remove(z)
    return h,out
if __name__=='__main__':
    R=[l.rstrip('\n').split('\t') for l in open(t.H+'/w/sorted.tsv')]; R=[r for r in R if r[3] not in('NOCOMPILE','TIMEOUT') and os.path.exists(r[5])]
    if len(sys.argv)>1: R=[r for r in R if r[0] in sys.argv[1:]]
    with ThreadPoolExecutor(6) as ex:
        n=0
        for (h,o),r in zip(ex.map(one,R),R):
            n+=1
            if len(set(o.values()))>1: print(h,r[2],'B',r[3],o,flush=True)
        print('done',n)
