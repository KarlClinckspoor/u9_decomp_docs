"""batch.py HEX:SIZE BASE.cpp  < edits: blocks 'name' then lines 'old => new' ; prints diff + compact pick list."""
import sys,os,re,ctrace as t,variants as V,rowpick as R
def picks():
    o=[]
    for l in open(t.LAST_LOG):
        m=re.match(r'PICK (\w+) +lr(\d+) +prio=(-?\d+) +save=(-?\d+) +tie=(\d+) refs=(\d+)',l)
        if m: o.append('%s=lr%s:%s/%s/r%s'%(m[1],m[2],m[3],m[5],m[6]))
    return o
def run(hexs,base,variants,k=9):
    hx,size=hexs.split(':'); o=V.orig(hx,int(size)); src=open(t.H+'/w/'+base).read()
    for n,eds in [('base',[])]+variants:
        s=src; bad=None
        for a,b in eds:
            if a not in s: bad=a
            s=s.replace(a,b)
        if bad: print(n,'NOT FOUND',bad[:50]); continue
        bf='_b_%d.cpp'%os.getpid(); vo='v_%d.obj'%os.getpid(); open(t.H+'/w/'+bf,'w').write(s); r=t.cc('w\\'+bf,'w\\'+vo,R.flags(t.H+'/w/'+bf,orig=t.H+'/w/'+base)); os.remove(t.H+'/w/'+bf)   # T10: per-process names
        if r.returncode: print(n,'ERR',r.stdout[-200:]); continue      # T9: CL leaves the old obj after an error
        fs=V.obj(t.H+'/w/'+vo); os.remove(t.H+'/w/'+vo); pool,_=R.pick(int(hx,16),int(size),fs); b=R.best(o,pool,V.cmp)   # T11
        if not b: print(n,'NOFUNC'); continue
        d=b[3]; print('%-10s diff %3d insns %d/%d '%(n,d[0],d[1],d[2]),' '.join(picks()[:k]),flush=True)
