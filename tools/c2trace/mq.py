"""mq.py FILE.cpp [--show HEX,HEX|all] [--skipped] [--rows OUT.tsv] [--pad A-B[:STEP] [--at LINE] [--only HEX,HEX]]   every function of a file in one compile.
Run from a match_eval_* folder. One line per function: address, size, differences, differences with registers and stack offsets hidden,
operand faults (operands.py: wrong numbers, literals, branches: 0 differences with faults is NOT a match).
Which address: a row (.tsv next to the file, manifest), else the address in the function's name (4xxxxx-7xxxxx; for
constructors a class called C65F7F0, not a tag such as Slot_65F7F0), else the file name (54F850.cpp: the closest of the rest); FILE.cpp.fun may
hold lines `HEX part-of-name`. Functions without one are listed as skipped, with the reason.
--rows writes func rows and the rows of all symbols for the functions without differences and faults (autorows.py).
--pad: how the file reacts to N unused typedefs before its first #include (or before --at LINE); prints N whenever the result changes."""
import sys,os,re,io,contextlib
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import quick as Q,variants as V,rowpick as R,operands as OP,fnindex
from ev import hidden,disp,_comp
from concurrent.futures import ThreadPoolExecutor
def addresses(src,names):
    """({symbol: address}, [(symbol, why skipped)])"""
    fun=[l.split() for l in open(src+'.fun') if l.strip()] if os.path.exists(src+'.fun') else []; row={}
    for f in R.rowfiles(src):
        for l in open(f,errors='replace'):
            c=l.rstrip('\n').split('\t')
            if len(c)>4 and c[0]=='func': row.setdefault(c[4].split(' ')[0],int(c[2],16))
    out={}; skip=[]
    for k in names:
        va=next((int(h,16) for h,s in fun if s in k),None) or row.get(k) or row.get(k.lstrip('_')) or OP.own(k)
        if not va:
            m=re.match(r'\?\?[01][A-Z]?([4-7][0-9A-Fa-f]{5})@',k); va=m and int(m[1],16)
        if not va: skip.append((k,'no address in the name and no row'))
        elif not Q.size_of('%X'%va): skip.append((k,'%06X is not the start of a function'%va))
        else: out[k]=va
    return out,skip
def score(ob,ads):
    fs=V.obj(ob); o={}
    for k,va in ads.items():
        h='%X'%va; z=Q.size_of(h); q=V.cmp(V.orig(h,z),fs[k]); o[k]=(q[0],hidden(q[3],q[4]),OP.check(h,z,ob,k,*q[3:6])[0],q)
    return o
def isfun(ob):
    S,Y=OP.coff(ob); return [y[0] for y in Y.values() if y[3]==0x20 and y[2]>0 and y[0][0]!='$']
def main():
    opt=lambda k:sys.argv[sys.argv.index(k)+1] if k in sys.argv else None; src=sys.argv[1] if len(sys.argv)>1 else '-'
    if src[0]=='-': sys.exit(__doc__)
    s=open(src,errors='surrogateescape').read(); ob,er=_comp(s,src,'mq')
    if not ob: sys.exit('compile error '+er)
    ads,skip=addresses(src,isfun(ob)); V.add_rows(R.rowfiles(src)); fs=V.obj(ob)
    for h in re.findall(r'(?<![0-9A-Za-z])([4-7][0-9A-F]{5})(?![0-9A-Za-z])',os.path.basename(src)):      # 54F850.cpp: ?run@Trig_54F850@@ is meant
        va=int(h,16); z=Q.size_of(h)
        if not z or va in ads.values(): continue
        b=R.best(V.orig(h,z),{k:fs[k] for k,_ in skip if k in fs and len(fs[k])*2>=z},V.cmp)
        if b: ads[b[1]]=va; skip=[q for q in skip if q[0]!=b[1]]; print('taken as %s because of the file name: %s'%(h,b[1]))
    only=(opt('--only') or '').upper().split(','); show=(opt('--show') or '').upper().split(',')
    if only!=['']: ads={k:v for k,v in ads.items() if '%X'%v in only}
    if opt('--pad'):
        os.remove(ob); m=re.match(r'(\d+)-(\d+)(?::(\d+))?$',opt('--pad')); L=s.split('\n'); at=int(opt('--at') or next((i+1 for i,l in enumerate(L) if l.startswith('#include')),1)); at=max(at,2) if 'vc5flags' in L[0] else at
        def one(n):
            o,e=_comp('\n'.join(L[:at-1]+[' '.join('typedef int zq%d;'%i for i in range(k,min(k+50,n))) for k in range(0,n,50)]+L[at-1:]),src,'p%d'%n)
            if not o: return n,'compile error '+e
            try: return n,' '.join('%X:%d%s'%(ads[k],q[0],'+%d faults'%len(q[2]) if q[2] else '') for k,q in score(o,ads).items() if q[0] or q[2]) or 'ALL 0'
            finally: os.remove(o)
        last=None
        with ThreadPoolExecutor(2) as ex:
            for n,t in ex.map(one,range(int(m[1]),int(m[2])+1,int(m[3] or 1))):
                if t!=last: print('N=%d: %s'%(n,t),flush=True)
                last=t
        print('tested up to N=%s'%m[2])
        return
    good=[]; T=score(ob,ads)
    for k,va in sorted(ads.items(),key=lambda z:z[1]):
        n,hd,F,q=T[k]; z=Q.size_of('%X'%va); print('%06X %5d B  diff %3d of %-4d hidden %3d  faults %d  %s%s'%(va,z,n,q[1],hd,len(F),k[:90],'' if n or F else '  ok'))
        for x in F[:4]: print('         '+x[1])
        if not n and not F: good.append((va,z,k))
        if ('%X'%va in show or 'ALL' in show) and n: disp(q)
    for why in sorted({w for _,w in skip}):
        z=[k for k,w in skip if w==why]; q=z if '--skipped' in sys.argv else z[:12]
        print('SKIPPED, %s (%d): %s%s'%(why,len(z),' '.join(k[:70] for k in q),'' if len(q)==len(z) else ' .. and %d more (--skipped lists all)'%(len(z)-len(q))))
    print('%d functions: %d without differences and faults, %d skipped'%(len(ads)+len(skip),len(good),len(skip))); os.remove(ob); out=opt('--rows')
    if out:
        import autorows as A
        with open(out,'w') as f: f.write(''.join('func\tFUN_%08x\t%08X\t%d\t%s\n'%(v,v,z,k) for v,z,k in good))
        for v,z,k in good:
            sys.argv=['autorows','%X'%v,src,'--fun',k,'--rows',out,'--size',str(z),'--append']; b=io.StringIO()
            with contextlib.redirect_stdout(b): A.main()
            for l in b.getvalue().splitlines():
                if l[0]=='#': print('%06X %s'%(v,l))
if __name__=='__main__': main()
