"""oasweep.py : every near miss tagged OA in w/classes.tsv, compiled with /Oa, alone, with a pad function, and with pad + typedefs -> w/oa.tsv"""
import os,sys,re
import ctrace as t,variants as V,rowpick as RP,declsweep as D
from tbatch import jumps
from sortmiss import kind
from concurrent.futures import ThreadPoolExecutor
zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\')
def one(l):
    h,size,kd,n,hint,src=l.rstrip('\n').split('\t'); size=int(size); src=os.path.abspath(os.path.join(t.H,src)); s=open(src,errors='replace').read(); i=src.rfind('/match'); folder=src[:i+1]+src[i+1:].split('/')[0]; o=V.orig(h,size); R=[]
    inc=[m.end() for m in re.finditer(r'(?m)^#include[^\n]*\n',s)]; at=inc[-1] if inc else 0
    base=[x for x in RP.flags(src) if x!='/Oa']   # T11
    for nm,fl,pre in [('plain',base,'')]+[('oa%s'%('' if k<0 else '+pad%d'%k),base+['/Oa'],'' if k<0 else D.decls(k,not D.HAS_FRONT.search(s))) for k in (-1,0,8,16,24)]:   # T5: no second zpad
        f=os.path.join(os.path.dirname(src),'_oa_%s.cpp'%h); ob=t.H+'/w/oa_%s.obj'%h; open(f,'w').write(s[:at]+pre+s[at:])
        r=t.cc(zp(f),zp(ob),fl+['/Iinclude'],cwd=folder,cl=t.vc5.CL); os.remove(f)
        if r.returncode: R.append((9999,nm,'ERR')); continue
        pool,_=RP.pick(int(h,16),size,V.obj(ob),src); x=RP.best(o,pool,V.cmp)   # T11: same pick as quick.py
        if x: R.append((x[0],nm,kind(x[3][3],x[3][4]),jumps(h,size,x[2],x[3][3],x[3][4])))
    return h,size,R,os.path.relpath(src,t.H)
if __name__=='__main__':
    L=[l for l in open(t.H+'/w/classes.tsv') if 'OA:' in l and '/match/src/' not in l]
    with ThreadPoolExecutor(6) as ex, open(t.H+'/w/oa.tsv','w') as out:
        for h,size,R,src in ex.map(one,L):
            if not R: print(h,size,'no result (every compile failed)',src,flush=True); continue   # review T10
            x=min(R); p=R[0]; z='%s\t%d\tplain %s\tbest %s\t%s'%(h,size,p[0],x,src); print(z,flush=True); out.write(z+'\n')
