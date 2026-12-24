"""flagsweep.py: compile every near miss of w/sorted.tsv with other optimiser flags; print where the difference count drops"""
import sys,os,subprocess,ctrace as t,variants as V,sortmiss as S
from concurrent.futures import ThreadPoolExecutor
SETS={'G6':['/G6'],'G4':['/G4'],'G3':['/G3'],'Oy-':['/Oy-'],'Op':['/Op'],'Os':['/Os'],'O1':['/O1','/Ob1'],'Oa':['/Oa'],'Ow':['/Ow'],'Ob2':['/Ob2'],'Oi-':['/Oi-'],'Gs-':['/Ge'],'Gy':['/Gy'],'Zi':['/Z7'],'Og-':['/Og-']}
KEEP=os.environ.get('SETS'); SETS={k:v for k,v in SETS.items() if not KEEP or k in KEEP.split()}
def one(r):
    h,size,src=r[0],int(r[2]),r[5]; i=src.rfind('/match'); folder=src[:i+1]+src[i+1:].split('/')[0] if i>=0 else t.H
    zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\'); o=V.orig(h,size); out={}
    s=S.sym(folder,int(h,16))
    for n,x in [('base',[])]+list(SETS.items()):
        ob=t.H+'/w/fs_%s.obj'%h
        try: q=t.cc(zp(src),zp(ob),list(dict.fromkeys(t.vc5.flags_for(src)))+x+['/Iinclude'],cwd=folder,cl=t.vc5.CL)
        except Exception: continue
        if q.returncode: return h,None
        fs=V.obj(ob); L=[(k,c) for k,c in fs.items() if s and k.lstrip('_')==s.lstrip('_')] or list(fs.items()); b=None
        for k,c in L:
            try: d=V.cmp(o,c)[0]
            except ValueError: continue
            if b is None or d<b: b=d
        out[n]=b
    if os.path.exists(ob): os.remove(ob)
    return h,out
if __name__=='__main__':
    R=[l.rstrip('\n').split('\t') for l in open(t.H+'/w/sorted.tsv')]; R=[r for r in R if r[3] not in('NOCOMPILE','TIMEOUT')]
    if len(sys.argv)>1: R=[r for r in R if r[0] in sys.argv[1:]]
    with ThreadPoolExecutor(8) as ex, open(t.H+'/w/flagsweep.tsv','w') as f:
        for (h,o),r in zip(ex.map(one,R),R):
            if not o or o.get('base') is None: continue
            f.write(h+'\t'+repr(o)+'\n'); f.flush()
            better={k:v for k,v in o.items() if v is not None and v<o['base']}
            if better: print(h,r[2],'B',r[3],'base',o['base'],better,flush=True)
