# corpus.py HEX.. : trace matched functions (one compile each) and score the rule; names from the manifest, sources found through obj/
import sys,os,pickle,glob; sys.path.insert(0,'scratch/sched'); import sched as S
E=S.Q.E; H=S.H+'/t/'; X=H+'symsrc.pkl'
def symsrc():
    if os.path.exists(X): return pickle.load(open(X,'rb'))
    m={}
    for o in glob.glob('obj/*.obj'):
        b=os.path.basename(o)[:-4]
        try: fn=E.Obj(o).fn
        except Exception: continue
        for s in fn: m.setdefault(s,b)
    pickle.dump(m,open(X,'wb')); return m
SYM={}
for l in open('manifest.tsv'):
    c=l.rstrip('\n').split('\t')
    if c[0]=='func': SYM[c[2][2:]]=(c[4],int(c[3]))
def run(h):
    s,n=SYM[h]; f='src/%s.cpp'%symsrc()[s]; b=H+h
    if not os.path.exists(b+'.log'): S.trace(f,b)
    fs=S.parse(b+'.log'); x=E.Obj(b+'.obj'); S.x_size=n; g,ins=S.choose(fs,x,x.fn[s]); return f,g,ins
def score(g):
    r=[0]*4; bad=[]
    for c in g['calls']:
        for b in c['blocks']:
            o=S.actual(b); s=S.simulate(b,b['cyc'][0]['fpmax'] if b['cyc'] else 0); m=o!=sorted(o); r[0]+=1; r[1]+=s==o; r[2]+=m; r[3]+=m and s==o
            if s!=o: bad.append((b,o,s))
    return r,bad
if __name__=='__main__':
    T=[0]*4
    for h in sys.argv[1:]:
        try: f,g,ins=run(h)
        except (KeyError,SystemExit) as e: print(h,'skipped',repr(e)[:200]); continue
        if not g: print(h,f,'not found in trace'); continue
        r,bad=score(g); T=[a+b for a,b in zip(T,r)]; print(h,f,'%d of %d blocks, moved %d of %d'%(r[1],r[0],r[3],r[2]),flush=True)
        for b,o,s in bad: print('   mode',b['mode'],[ (i,p,q) for i,(p,q) in enumerate(zip(o,s)) if p!=q][:1],len(o),'at',sorted(g['emit'][n.ins,n.opc][0] for n in b['n'].values() if (n.ins,n.opc) in g['emit'])[:1])
    print('TOTAL %d of %d blocks; blocks where something moved: %d of %d'%(T[1],T[0],T[3],T[2]))
