"""declprom.py [HEX..]: promote the results of declsweep.py (w/decl_a.tsv, best = 0). The shared headers in match/include/cls can shift the
numbering, so the count is searched again on the file as it will be promoted."""
import sys,os,re,subprocess,ctrace as t,variants as V,sortmiss as S,declsweep as D,rowpick as RP
R=[l.rstrip('\n').split('\t') for l in open(t.H+'/w/decl_%s.tsv'%os.environ.get('OUT','a'))]; R=[r for r in R if r[4]=='0' and (len(sys.argv)<2 or r[0] in sys.argv[1:])]
M=os.path.abspath(t.H+'/../match'); W=os.path.abspath(t.H+'/../model_eval/work'); zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\')
for r in R:
    h,size,src=r[0],int(r[1]),os.path.abspath(r[6]); d=re.sub(r'/(match[^/]*)/.*',r'/\1',src)
    import glob
    tsv=next((p for p in (os.path.splitext(src)[0]+'.tsv',re.sub(r'_[^/_]*\.cpp$','.tsv',src),d+'/scratch/%s.tsv'%h,d+'/scratch/00%s.tsv'%h) if os.path.exists(p)),None)
    if not tsv: print(h,'NO ROWS',src); continue
    s=open(src).read(); s=re.sub(r'#include "(?!cls/)([^"]+\.h)"',lambda m:'#include "cls/%s"'%os.path.basename(m[1]) if os.path.exists(M+'/include/cls/'+os.path.basename(m[1])) else m[0],s)
    if __import__('oaflags').in_range(int(h,16)) and '/Oa' not in s: s='// vc5flags: /Oa\n'+s
    o=V.orig(h,size); sy=next((l.split('\t')[4].strip() for l in open(tsv) if l.startswith('func') and l.split('\t')[2].upper().lstrip('0')==h),None); f=W+'/prom_%s.cpp'%h; best=(999,0); err=''
    for k in [int(r[5])]+list(range(0,66)):
        open(f,'w').write(D.place(s,k,D.FRONT!='none',name='zpad_%s'%h)); q=t.cc(zp(f),zp(t.H+'/w/dp_%d.obj'%os.getpid()),RP.flags(f,orig=src)+['/Iinclude'],cwd=M,cl=t.vc5.CL)   # T5: no second zpad; FRONT=none keeps the target first
        if q.returncode: err=q.stdout[-200:]; break
        fs=V.obj(t.H+'/w/dp_%d.obj'%os.getpid()); c=fs.get(sy) or fs.get('_'+(sy or '')) 
        if c is None: err='symbol %s not in object'%sy; break
        n=V.cmp(o,c)[0]
        if n<best[0]: best=(n,k)
        if n==0: break
    if best[0]: print(h,size,'B best',best,err); continue
    q=subprocess.run([sys.executable,'model_eval/promote_one.py',f,os.path.abspath(tsv),h],cwd=t.H+'/..',capture_output=True,text=True,env=dict(os.environ,V='1'))
    print(h,size,'B k=%d'%best[1],(q.stdout.strip().split('\n') or [''])[-1][:420],q.stderr[-200:],flush=True)
