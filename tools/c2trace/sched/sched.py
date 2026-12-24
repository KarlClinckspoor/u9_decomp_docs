"""sched.py HEX FILE.cpp [--at OFF[,OFF..]] [--all] [--post|--pre] : how C2's instruction scheduler ordered the code of one function.
   --at 95a      only the blocks holding our code offset 95a (hex, offset in OUR function)     --all  also blocks where nothing moved
   --score       re-run the rule (model below) on every block and compare with what C2 did
   --prove       compile with and without the tracer and compare the objects
   --log F       keep the log + object as F.log, F.obj; if F.log exists it is USED, not compiled again (delete it after a source change)
Per block: instructions in the order before scheduling (# = tie-break number), h = height, prio, what each waits for (pred:latency), and
then every choice with the other candidates and why they lost.
Run it from the run folder (like quick.py). The rule and the C2 addresses: README_sched.md. Nothing is changed in the generated code."""
import sys,os,re,struct,collections
H=os.path.dirname(os.path.abspath(__file__)); C=H
while not os.path.exists(C+'/ctrace.py'):
    if os.path.exists(C+'/c2trace/ctrace.py'): C+='/c2trace'; break
    C=os.path.dirname(C)
sys.path.insert(0,C)
_a=sys.argv; sys.argv=['x']; import quick as Q; sys.argv=_a
t=Q.t; z=Q.zp
IMG=open(C+'/../../toolchain/msvc5-sp3/BIN/C2.EXE','rb').read(); _o=lambda v:v-0x48e000+0x8d200
def table(op): return struct.unpack_from('<iii',IMG,_o(0x4922c8)+12*op) if op<0x11b else (0,0,0x300)      # latency, cycles busy, pairing class
def trace(src,base,fl=None,plain=False):
    fl=list(fl if fl is not None else Q.R.flags(src)); fl+=[x for x in t.vc5._marker_flags(os.path.abspath(src)) if x not in fl]
    if not plain: fl+=['/B2'+z(H+'/sched.exe')]
    t.vc5.ENV['C2REAL']=z(C+'/bin/C2R.EXE')
    r=t.cc(z(src),z(base+'.obj'),list(dict.fromkeys(fl))+['/Iinclude'],cwd=os.getcwd(),cl=t.vc5.CL,log=z(base+'.log'))
    if r.returncode: sys.exit('COMPILE ERROR\n'+'\n'.join(l for l in r.stdout.splitlines() if 'error' in l)[:1500]+r.stderr[-300:])
class Node: pass
def parse(path):
    """-> functions: {'calls':[{'mode','cpu','blocks':[{'n':{seq:Node},'order':[seq],'cyc':[..]}]}],'emit':{ins:(off,opc)}}"""
    fs=[]; cur=None; b=None
    for l in open(path,errors='replace'):
        k=l[0]; w=l.split()
        if k=='S':
            if cur is None or cur['emit'] or w[1]=='1': cur={'calls':[],'emit':{}}; fs.append(cur)
            cur['calls'].append({'mode':int(w[1]),'cpu':int(w[2]),'blocks':[]})
        elif k=='M' and cur is not None: cur['emit'].setdefault((w[2],int(w[3],16)),(int(w[1],16),int(w[3],16)))
        elif k=='B': b={'mode':int(w[1]),'before':(int(w[2],16),int(w[3],16)),'n':collections.OrderedDict(),'cyc':[],'fix':[]}; cur['calls'][-1]['blocks'].append(b)
        elif k=='N':
            n=Node(); n.seq=int(w[1]); n.ins=w[2]
            for q in w[3:]:
                if q.startswith('src:'): break
                a,v=q.split('='); setattr(n,a,int(v,16) if a in('opc','fl','ty','nf') else int(v))
            n.raw=l[l.index('src:'):].strip(); n.succ=[]; n.pred=[]; b['n'][n.seq]=n
        elif k=='E': b['n'][int(w[1])].succ.append((int(w[2]),int(w[3],16),int(w[4]),int(w[5],16)&31))
        elif k=='C':
            p=l.split(':',1); b['cyc'].append({'c':int(w[1]),'fpmax':int(w[2]),'fp':int(w[3]),'ready':[tuple(map(int,q.split(','))) for q in p[1].split()],'ev':[]})
        elif k in 'TWXLPF' and b and b['cyc'] and len(w)>1: b['cyc'][-1]['ev'].append((k,)+tuple(map(int,w[1:])))
    for f in fs:
        for c in f['calls']:
            for b in c['blocks']:
                for n in b['n'].values():
                    for s,kd,la,so in n.succ: b['n'][s].pred.append((n.seq,kd,la,so))
    return fs
# ---- the rule, written out; works from the instructions, edges and latencies only ----------------------------------------------------------
W={1:(15,0),0:(16,16)}                                      # weights at 0x492288 / 0x493018 (row 2 = /GB and /G5): reads memory, fp store
def heights(b):
    h={}
    for n in reversed(list(b['n'].values())): h[n.seq]=0 if not n.succ else 1+max(la+h[s] for s,_,la,_ in n.succ)
    return h
def prio(n,h,mode):
    if n.ins=='0': return h<<13
    return (h<<13)+(len(n.succ)>>5)+((n.nf>>5&1)<<W[mode][0])+((n.nf>>6&1)<<W[mode][1] if n.ty&0xf000==0x4000 else 0)
FPD={o:-1 for o in (0x4b,0x4c,0x4d,0x4e,0x4f,0x50,0x53,0x5b,0x5d,0x63,0x69,0x86,0x91,0x92,0xd2)}; FPD.update({o:1 for o in (0x56,0x60,0x64,0x7f,0x80,0x81,0x82,0x83,0x84,0x88,0x90,0x94)}); FPD.update({0x5e:-2,0xd3:-2})
def fpdelta(n):                                             # 0x417aa0: change of the fp stack depth
    if n.ins=='0': return 0
    if n.fl&0xff==0xd or n.opc in(0x16c,0x13c):             # calls: results minus arguments on the fp stack
        s,d=n.raw.split('dst:'); f=lambda t:sum(q.split(':')[0]=='1' and q.split(':')[5]=='4000' for q in t.replace('src:','').split())
        return f(d)-f(s)
    return FPD.get(n.opc,0) if n.ty&0xf000==0x4000 else 0
def simulate(b,fpmax,tie=None):
    """order in which C2 takes the instructions; tie=None: lower # first"""
    N=b['n']; mode=b['mode']; h=heights(b); pr={s:prio(n,h[s],mode) for s,n in N.items()}; base=dict(pr)
    # the dump is taken after soft edges were marked: npred = all, soft = those that may be crossed
    np={s:n.npred for s,n in N.items()}; so={s:n.soft for s,n in N.items()}; early={s:0 for s in N}; done=set(); ready=[]
    seqs=list(N); first,last=seqs[0],seqs[-1]; busy=[0]*4; mul=0; fp=0; prev=None; out=[]
    add=lambda s: ready.append(s)
    done.add(first)
    for s,kd,la,sf in N[first].succ:
        np[s]-=1
        if np[s]==so[s]: add(s)
    c=0; free=lambda p: p>3 or busy[p]<1
    key=lambda s:(-pr[s],s if tie is None else tie(s))
    while ready and c<20000:
        ready.sort(key=key)
        if mode==1 and len(ready)>1:
            if fpmax+fp>=8 and pr[ready[0]]!=0:
                for s in ready: pr[s]=0; early[s]=c
                busy=[0]*4
            elif fpmax+fp<8 and pr[ready[0]]==0 and fp+2<8:
                for s in ready: pr[s]=base[s]
            ready.sort(key=key)
        if ready[0]==last: break
        picks=[]
        for slot in (0,1):
            ready.sort(key=key)                             # 0x43170c keeps the list sorted: an instruction freed in this cycle competes at once
            if not ready or ready[0]==last: break
            for s in ready:
                if s==last: s=None; break
                n=N[s]; cl=n.nf&7; pipe=-1
                if n.opc==0x46 and mul>0: continue
                if mode==1 and fp>6 and fp+fpdelta(n)>8: continue
                if slot==0:
                    if cl>=4: pipe=0 if all(free(p) for p in range(4)) else -1
                    elif free(cl) and free(cl+1): pipe=cl
                else:
                    a=table(N[picks[0]].opc)[2]; m=table(n.opc)[2]
                    ok=(a==0x102 and n.opc==0x5f) if N[picks[0]].ty&0xf000==0x4000 else (a in(0,0x100) and m in(0,0x200))
                    pipe=cl+1 if ok else -1
                if pipe<0: continue
                if np[s] and any(kd>=0x10 and p not in done and np[p]==so[p] and early[p]<=c+1 for p,_,_,kd in n.pred): continue
                if mode==0:                                             # 0x431b6a: right behind an fxch no integer instruction while an fp one can go
                    ch=[N[q].opc for q in out[-2:]]; ch=([b['before'][1],b['before'][0]]+ch)[-2:]
                    if (ch[1]==0x5f or ch[1]==0x138 and ch[0]==0x5f) and n.ty>>12 in(1,2,3) and any(q!=last and N[q].ty&0xf000==0x4000 and early[q]<=c+1 for q in ready): continue
                w=max(busy[pipe] if pipe<4 else 0,0)
                if early[s]>w+c: continue
                break
            else: s=None
            if s is None: break
            ready.remove(s); done.add(s); picks.append(s); n.pipe=pipe
            for q,kd,la,sf in n.succ:
                early[q]=max(early[q],la+w+c); was=np[q]==so[q]
                if sf: so[q]-=1
                np[q]-=1
                if not was and np[q]==so[q]: add(q)
        for s in picks:
            n=N[s]; p=n.pipe&7
            if n.opc==0x46: mul=2
            if p<4: busy[p]=max(busy[p],0)+table(n.opc)[1]
            if mode==1: fp+=fpdelta(n)
        out+=picks; c+=1; busy=[x-1 for x in busy]; mul-=1
    return out
def actual(b): return [e[1] for c in b['cyc'] for e in c['ev'] if e[0]=='P']
# ---- printing ------------------------------------------------------------------------------------------------------------------------------
KIND={1:'result used',2:'anti (register written later)',4:'overwritten',0x20:'flags/memory',0x40:'memory',0x80:'memory',0x80000:'block edge'}
def pick_function(h,src,obj):
    size=Q.size_of(h) if h else None; b=Q.best(h,size,obj,src); x=Q.E.Obj(obj); at=x.fn[b[1]]
    return b,x,at
def choose(fs,x,at):
    """the traced function whose code offsets are those of the object's function"""
    ins={i.address-at[1]:i for i in x.insns(at,60000)}; best=None
    for f in fs:
        o=[v[0] for v in f['emit'].values()]
        if not o: continue
        s=(sum(q in ins for q in o)/len(o),len(o)); m=max(o)
        if s[0]>.9 and (best is None or abs(m-x_size)<best[0]) : best=(abs(m-x_size),f)
    return best and best[1],ins
x_size=0
NOCODE={0x138:'(fp copy, no code)',0x178:'(fp stack at the end)',0x179:'(fp stack at the start)'}
def text(n,f,ins):
    if n.ins=='0': return '(start)' if n.seq==0 else '(end)'
    if n.opc in NOCODE: return NOCODE[n.opc]+' '+n.raw.replace('src: ','')[:34]
    e=f['emit'].get((n.ins,n.opc))
    if e and e[0] in ins: i=ins[e[0]]; return '%s %s'%(i.mnemonic,i.op_str.replace('dword ptr ','').replace('ptr ',''))
    return 'op_%x %s'%(n.opc,n.raw[:60])
def why(e,cy,b,win):
    k,s=e[0],e[1]; n=b['n'][s]
    if k=='T': return 'does not fit beside the first one of this cycle, or its unit is busy'
    if k=='W': return 'waits: the push/add esp/index change it may cross is about to go'
    if k=='X': return 'waits: an fp instruction is ready behind fxch'
    if k=='L': return 'operand ready in cycle %d, now %d'%(e[2],e[3])
def show(b,f,ins,out=print):
    N=b['n']; o=actual(b); T={s:text(n,f,ins) for s,n in N.items()}; off={s:None if n.opc in NOCODE else f['emit'].get((n.ins,n.opc),(None,))[0] for s,n in N.items()}
    v=[q for q in off.values() if q is not None]
    out('== block %s, %s register allocation, %d instructions%s'%('%x-%x'%(min(v),max(v)) if v else '?','before' if b['mode'] else 'after',len(o),'' if o!=sorted(o) else ' (nothing moved)'))
    out('   #   at    h  prio    before scheduling%swaits for (#:latency, ~ = may be crossed by changing the offset)'%(' '*26))
    for s,n in N.items():
        if n.ins=='0': continue
        fl=('m' if n.nf&0x20 else ' ')+('s' if n.nf&0x40 and n.ty&0xf000==0x4000 else ' ')
        out('  %3d %5s %3d %6.2f%s %-44s %s'%(s,'%x'%off[s] if off[s] is not None else '-',n.h,n.prio/8192,fl,T[s][:44],' '.join('%d:%d%s'%(p,la,'~' if so else '') for p,_,la,so in n.pred if p)))
    out('   choices (prio in units of one height; m = reads memory +%d, s = fp store +%d):'%((4,0) if b['mode'] else (8,8)))
    for cy in b['cyc']:
        lose=[]; pr={s:p for s,p,_ in cy['ready']}
        for e in cy['ev']:
            if e[0]=='P':
                rest=[s for s,_,_ in cy['ready'] if s!=e[1] and s not in [q[0] for q in lose] and N[s].ins!='0' and pr.get(s,-1)<=pr.get(e[1],1<<40)]
                r=[]; me=pr.get(e[1],N[e[1]].prio); rest=[s for s in rest if pr[s]<=me]
                for s in rest[:6]: r.append('#%d %s'%(s,'TIE, higher #' if pr[s]==me else 'prio %.2f'%(pr[s]/8192)))
                out('   cycle %-3d%s #%-3d %-40s%s%s'%(cy['c'],' ' if e[3]==0 else '+',e[1],T[e[1]][:40],' prio %.2f'%(me/8192)+('' if e[1] in pr else ' (just freed)'),(' | after it: '+', '.join(r) if r else '')+(' | passed over: '+'; '.join('#%d (%s)'%q for q in lose) if lose else ''))); lose=[]
            elif e[0]!='F': lose.append((e[1],why(e,cy,b,None)))
        if b['mode'] and cy['fpmax']+cy['fp']>=8: out('            fp stack: %d in use + %d needed >= 8: priorities off, original order'%(cy['fp'],cy['fpmax']))
def main():
    global x_size
    a=[]; opt={}; av=sys.argv[1:]; i=0
    while i<len(av):
        if av[i] in('--at','--log'): opt[av[i]]=av[i+1]; i+=1
        elif av[i][:2]=='--': opt[av[i]]=1
        else: a.append(av[i])
        i+=1
    if len(a)<2: sys.exit(__doc__)
    h=a[0].upper(); src=a[1]; base=opt.get('--log') or H+'/w_%d'%os.getpid()
    if '--log' not in opt or not os.path.exists(base+'.log'): trace(src,base)
    if '--prove' in opt:
        trace(src,base+'p',plain=True); p,q=open(base+'.obj','rb').read(),open(base+'p.obj','rb').read(); d=[i for i in range(min(len(p),len(q))) if p[i]!=q[i] and not 4<=i<8]
        print('object with and without tracer: %d and %d bytes, %d differ (the time stamp, bytes 4-7, left out)'%(len(p),len(q),len(d)))
        os.remove(base+'p.obj')
    fs=parse(base+'.log'); b,x,at=pick_function(h,src,base+'.obj'); x_size=len(b[2]); f,ins=choose(fs,x,at)
    print('%s: %s, %d of %d instructions differ from the original'%(src,b[1],b[0],len(b[3])))
    if '--log' not in opt: os.remove(base+'.obj'); os.remove(base+'.log')
    if not f: sys.exit('function not found in the trace')
    at=[int(q,16) for q in opt['--at'].split(',')] if '--at' in opt else None
    tot=ok=mv=mo=0
    for c in f['calls']:
        if '--post' in opt and c['mode'] or '--pre' in opt and not c['mode']: continue
        for b in c['blocks']:
            o=actual(b); offs=[f['emit'][n.ins,n.opc][0] for n in b['n'].values() if (n.ins,n.opc) in f['emit']]
            if '--score' in opt:
                s=simulate(b,b['cyc'][0]['fpmax'] if b['cyc'] else 0); tot+=1; ok+=s==o; m=o!=sorted(o); mv+=m; mo+=m and s==o
                if s!=o: print('model wrong: block at %x mode %d: C2 %s\n   model %s'%(min(offs) if offs else -1,b['mode'],o,s))
                continue
            if at is not None:
                if not offs or not any(min(offs)<=q<=max(offs) for q in at): continue
            elif o==sorted(o) and '--all' not in opt: continue
            show(b,f,ins)
    if '--score' in opt: print('rule predicts %d of %d blocks exactly; of the blocks where something moved: %d of %d'%(ok,tot,mo,mv))
if __name__=='__main__': main()
