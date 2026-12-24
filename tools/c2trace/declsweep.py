"""declsweep.py [HEX..]: put k unused declarations in front of each near miss (VC5's operand order and scheduling depend on symbol numbering)
env KS="1 2 3" chooses the counts (KS=pred: one K per class the predictor finds in 0-600, see predks()), FRONT=fn|none|both
(an emitted function in front, the default; none for a target that must stay first in its file, rule 184), OUT=name;
writes w/decl_OUT.tsv: HEX size kind base best k (k is "n" or "n/nofn" when FRONT=both picked the variant without a function)"""
import sys,os,re,ctrace as t,variants as V,sortmiss as S,rowpick as R
from concurrent.futures import ThreadPoolExecutor
KS_DEF=[1,2,3,4,6,8,10,12,14,16,18,20,24,28,32,36,40,44,48,52,56,60,64]
KS=KS_DEF if os.environ.get('KS','pred')=='pred' else [int(x) for x in os.environ['KS'].split()]
FRONT=os.environ.get('FRONT','fn')
HAS_FRONT=re.compile(r'(?m)^\s*(?:static\s+)?void\s+zpad\w*\s*\(\s*(?:void)?\s*\)\s*\{\s*\}')
def decls(k,front=True,name='zpad'):   # an emitted function first (VC5 sizes the first function of a file differently), then k names
    return ('void %s(){}\n'%name if front else '')+''.join('typedef int zd%d;\n'%i for i in range(k))
def place(txt,k,front=True,name='zpad'):
    # review T5: never a second zpad (C2084); front=False keeps the target first in its file (rule 184)
    m=re.match(r'(?:\s*//[^\n]*\n)*',txt).end(); return txt[:m]+decls(k,front and not HAS_FRONT.search(txt),name)+txt[m:]
def predks(src,sym,front=True,lo=0,hi=600,flags=None):
    """review T6: one K per signature class the predictor sees for sym in lo..hi, or None. Two traced compiles:
    about 2-4 min for an area file (measured 3.6 min on cls_area_4a19f0_all), so it pays off only when the fixed
    list (0-64) found nothing and the needed pad may be larger (rules 168/176/178: up to 600-1100)."""
    import subprocess,tempfile
    txt=open(src,errors='surrogateescape').read(); base=place(txt,0,front)
    at=base.count('\n',0,re.match(r'(?:\s*//[^\n]*\n)*',txt).end()+len(base)-len(txt))+1   # line after the inserted block
    d=tempfile.mkdtemp(dir=t.H+'/w'); f=os.path.join(os.path.dirname(src),'_pk_%d.cpp'%os.getpid()); open(f,'w',errors='surrogateescape').write(base)
    try:
        r=subprocess.run([sys.executable,t.H+'/predictor/predict.py',f,'--func',sym or '','--range','%d-%d'%(lo,hi),'--pad','typedef int zd#;','--at',str(at),'--keep',d],capture_output=True,text=True,timeout=600)
    except Exception: return None
    finally:
        os.remove(f); __import__('shutil').rmtree(d,ignore_errors=True)
    ks=[int(x) for x in re.findall(r'\(try K=(\d+)\)',r.stdout)]
    return sorted(set(ks)) or None
def one(r):
    h,size,src=r[0],int(r[2]),r[5]; i=src.rfind('/match'); folder=src[:i+1]+src[i+1:].split('/')[0] if i>=0 else t.H
    zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\'); o=V.orig(h,size); s=S.sym(folder,int(h,16)); txt=open(src,errors='surrogateescape').read()
    ob=t.H+'/w/ds_%s.obj'%h; f=os.path.join(os.path.dirname(src),'_ds_%s.cpp'%h); out={}
    fx=['/Oa'] if __import__('oaflags').in_range(int(h,16)) else []
    ks=KS; fr=[True,False] if FRONT=='both' else [FRONT!='none']
    if os.environ.get('KS')=='pred': ks=predks(src,s,fr[0]) or KS_DEF
    for k in ['raw']+[(q,x) for x in fr for q in ([0]+[y for y in ks if y])]:
        if k!='raw': k=k[0] if k[1] else '%d/nofn'%k[0]
        q_,fn_=(int(str(k).split('/')[0]),'/nofn' not in str(k)) if k!='raw' else (0,True)
        open(f,'w',errors='surrogateescape').write(txt if k=='raw' else place(txt,q_,fn_))
        try: q=t.cc(zp(f),zp(ob),R.flags(f,orig=src)+fx+['/Iinclude'],cwd=folder,cl=t.vc5.CL)
        except Exception: continue
        if q.returncode: break
        pool,_=R.pick(int(h,16),size,V.obj(ob),src); b=R.best(o,pool,V.cmp); b=b and b[0]   # T11
        if b is not None: out[k]=b
        if b==0: break
    for z in (ob,f):
        if os.path.exists(z): os.remove(z)
    return out
if __name__=='__main__':
    R=[l.rstrip('\n').split('\t') for l in open(t.H+'/w/sorted.tsv')]; R=[r for r in R if r[3] not in('NOCOMPILE','TIMEOUT') and os.path.exists(r[5]) and '/match/src/' not in r[5]]
    if len(sys.argv)>1: R=[r for r in R if r[0] in sys.argv[1:]]
    if not R: sys.exit('declsweep.py: none of these functions is in w/sorted.tsv with a saved file; nothing done')
    W_=os.path.join(os.getcwd(),'scratch') if 'match_eval_' in os.getcwd() else t.H+'/w'   # 2026-12-22: from a worker's folder never write to the shared w/
    OUT_=os.path.join(W_,'decl_%s.tsv'%os.environ.get('OUT','a'))
    if os.path.exists(OUT_) and os.path.getsize(OUT_): os.replace(OUT_,OUT_+'.bak')          # keep the previous results
    with ThreadPoolExecutor(8 if W_.endswith('/w') else 2) as ex, open(OUT_,'w') as w:
        for r,o in zip(R,ex.map(one,R)):
            if not o: continue
            k=min(o,key=lambda k:(o[k],-1 if k=='raw' else int(str(k).split('/')[0]))); w.write('\t'.join(map(str,(r[0],r[2],r[3],o.get('raw'),o[k],k,r[5])))+'\n'); w.flush()
            if o[k]<o.get('raw',999): print(r[0],r[2],'B',r[3],'base',o.get('raw'),'->',o[k],'with',k,'declarations',flush=True)
    print('done')
