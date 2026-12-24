import rowpick as R
import re,os,ctrace as t,variants as V
import capstone,mcheck
_md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); _s=mcheck.sections(mcheck.ORIG)
def tgt(op):    # review T2: capstone prints targets below 10 in decimal ('jne 5'): those are branches too
    return int(op,0) if re.match(r'^(0x[0-9a-f]+|\d+)$',op) else None
def jumps(h,n,c,A,B):   # number of branches that go to another instruction (the loose comparison hides it)
    if len(A)!=len(B): return -1
    va=int(h,16); I=list(_md.disasm(mcheck.read_bytes(mcheck.ORIG,_s,va,n),va)); J=list(_md.disasm(bytes(c[0] if isinstance(c,tuple) else c),0)); a={i.address:k for k,i in enumerate(I)}; b={i.address:k for k,i in enumerate(J)}; w=0
    for x,y in zip(I,J):
        tx,ty=tgt(x.op_str),tgt(y.op_str)
        if x.mnemonic.startswith('j') and y.mnemonic.startswith('j') and tx is not None and ty is not None and a.get(tx)!=b.get(ty) and not (a.get(tx) is None and b.get(ty,len(I))>=len(I)): w+=1
    return w
def run(h,size,srcfolder,src,variants,fl=None):
    """variants: [(name,[(old,new)])]; compiles inside srcfolder; prints difference count, kind and temps"""
    import sortmiss as S
    H=t.H; o=V.orig(h,size); full=open(os.path.join(srcfolder,src)).read(); zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\')
    for n,eds in [('base',[])]+variants:
        s=full; bad=[a for a,b in eds if a not in s]
        for a,b in eds: s=s.replace(a,b)
        if bad: print(n,'NOT FOUND',bad[0][:60]); continue
        P=os.getpid(); f=os.path.join(srcfolder,os.path.dirname(src),'_ct_%d.cpp'%P); open(f,'w').write(s)   # T10: per-process names
        r=t.cc(zp(f),zp(H+'/w/ct_%d.obj'%P),(fl or R.flags(f,orig=os.path.join(srcfolder,src)))+['/Iinclude'],log=zp(H+'/w/ct_%d.log'%P),cwd=srcfolder); os.remove(f)
        if r.returncode: print(n,'ERR',r.stdout.strip()[-160:]); continue
        fs=V.obj(H+'/w/ct_%d.obj'%P); pool,_=R.pick(int(h,16),size,fs,os.path.join(srcfolder,src)); b=R.best(o,pool,V.cmp)   # T11
        best=b and b[3]+(b[1],)
        if not best: print(n,'NOFUNC'); continue
        segs=open(H+'/w/ct_%d.log'%P).read().split('FUNC\n')[1:]; T=''
        if len(segs)==len(fs): T=' '.join(re.findall(r'TEMP (\w+)',segs[list(fs).index(best[6])].split('RESET\n')[-1]))
        j=jumps(h,size,fs[best[6]],best[3],best[4]); print('%-12s diff %2d %s insns %d/%d %s temps: %s'%(n,best[0],S.kind(best[3],best[4]),best[1],best[2],'JUMPS %d'%j if j>0 else '',T[:60]),flush=True)
        if os.environ.get('SHOW')==n:
            import difflib
            for op,a,b,e,f in difflib.SequenceMatcher(None,best[3],best[4],autojunk=False).get_opcodes():
                if op=='equal': print('     %d-%d: %s'%(a,b-1,' ; '.join(best[3][a:b]) if b-a<5 else ' ; '.join(best[3][a:a+2])+' ... '+' ; '.join(best[3][b-2:b])))
                else: print('   - %d: '%a+' ; '.join(best[3][a:b])); print('   + '+' ; '.join(best[4][e:f]))
