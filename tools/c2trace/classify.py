"""classify.py [HEX..] : for each near miss in w/sorted.tsv say which known rule (README.md) its difference points to -> w/classes.tsv
Run inventory.py and sortmiss.py first (they leave the objects in w/log). Hints are ordered from most to least reliable."""
import rowpick as R
import sys,os,re,difflib,collections
import ctrace as t,variants as V,ehread as eh
from tbatch import jumps
from sortmiss import kind,comm,noreg,noslot
def frame(a):
    for x in a[:16]:
        m=re.match(r'sub esp, (0x[0-9a-f]+|\d+)$',x)
        if m: return int(m[1],0)
    return 0
def count(a,rx): return sum(bool(re.search(rx,x)) for x in a)
def hints(h,size,src,p=None):
    o=V.orig(h,size); p=p or t.H+'/w/log/%s.obj'%h
    pool,_=R.pick(int(h,16),size,V.obj(p),src); b=R.best(o,pool,V.cmp)   # T11: same pick as quick.py
    if not b: return 'NOFUNC',0,[]
    best=(b[3],b[1],b[2])
    (n,_,_,a,b,m),k,c=best; H=[]; kd=kind(a,b); j=jumps(h,size,c,a,b)
    if kd=='SAME' and j<=0: H.append('SOLVED: promote it')
    x=eh.Obj(p); ea=eh.ehmap(eh.Exe(),int(h,16)); eb=eh.ehmap(x,x.fn[k]) if k in x.fn else None
    if eh.shape(ea)!=eh.shape(eb): H.append('EHMAP: locals/bases with destructors differ (ehread.py): %s'%('orig has no frame' if ea is None else 'ours has no frame' if eb is None else '%d/%d states'%(len(ea),len(eb))))
    if j>0: H.append('SCOPE: %d branches go to another place (side.py)'%j)
    fa,fb=frame(a),frame(b)
    if fa>fb and fa-fb>=8: H.append('FRAME +%d: value returned by a call, or an inlined function (their temporaries do not share slots)'%(fa-fb))
    if fa<fb: H.append('FRAME %d: one local too many, or locals that should be in separate scopes'%(fa-fb))
    ra,rb=count(a,r'^ret'),count(b,r'^ret')
    # rules 182-184: C2 copies an exit block of estimate <= 20 bytes (-3 disp32, -1 first in file); never merges tails
    if ra>rb: H.append('RETURNS %d/%d: the original copies its exit: it was first in its .cpp (put nothing in front, FRONT=none) or its exit is smaller; model_eval/shapescan.py --va says which'%(ra,rb))
    if ra<rb: H.append('RETURNS %d/%d: the original shares one exit: one return/goto end in the source, or ours is first in its file (put a function in front); shapescan.py --va says which'%(ra,rb))
    D=[(a[i1:i2],b[j1:j2]) for g,i1,i2,j1,j2 in m.get_opcodes() if g!='equal']; da=[x for p,q in D for x in p]; db=[x for p,q in D for x in q]
    if count(da,r'^set')>count(db,r'^set'): H.append('SETCC: x = a < b ? true : false, or a comparison stored in a bool')
    if count(da,r', 0xff$')>count(db,r', 0xff$') or count(da,r'^and .*, 1$')>count(db,r'^and .*, 1$'): H.append('MASK: (u8) cast, or if (..) return 1; return 0;')
    if count(a,r'^call')!=count(b,r'^call'): H.append('CALLS %d/%d: a helper is inlined or missing'%(count(a,r'^call'),count(b,r'^call')))
    A,B=collections.Counter(noslot(noreg(comm(x))) for x in a),collections.Counter(noslot(noreg(comm(x))) for x in b); more=[x for x in (A-B).elements()]; less=[x for x in (B-A).elements()]
    if __import__('oaflags').in_range(int(h,16)) and '/Oa' not in open(src,errors='replace').readline(): H.append('OA: UI library, needs /Oa')
    if any(re.match(r'mov R, \[',x) for x in more) and len(a)>len(b) and not H: H.append('RELOAD: original reads memory again: reference or member used directly instead of a local')
    if any(re.match(r'mov R, \[',x) for x in less) and len(a)<len(b) and not H: H.append('KEPT: original keeps a value: use a local, or /Oa')
    if any('fxch' in x for x in more+less) or (count(da,r'^f') and sorted(da)==sorted(db)): H.append('FPORDER: order of float operands; separate named floats')
    if not more and not less and kd!='SAME':
        if kd=='OPERAND': H.append('OPERAND: swapped base/index: pointer or left operand of +; then declsweep.py')
        elif kd=='STACK': H.append('STACK: slot order: size, reference count, first reference')
        elif kd=='ORDER': H.append('ORDER: same instructions in another order: equal height -> source shape (compound assignment, statement order); height +1 -> missing dependency (volatile, alias); declsweep.py')
        else: H.append('REGS: same instructions, other registers: priorities (README 1), number of references; declsweep.py')
    v=[(p[0],q[0]) for p,q in D if len(p)==len(q)==1 and p[0].split()[0]=='mov' and q[0].split()[0]!='mov']
    if any('lea' in q for p,q in v): H.append('LEA/MOV: value kept in two variables')
    if any(x[:1]=='f' for x in da+db) and any('fxch' in x or x[:3] in ('fld','fil','fmu') for x in da+db) and count(a,r'^fi?mul'): H.append('FPPROD: a product is loaded in the other order: write (float)(a * b) or (double)(a * b) (rule 202); respell.py --only prodcast,swapop tries them all')
    W=r'^cmp (?:[abcd]x|[sd]i|bp|word ptr \[.*\]), (?:[abcd]x|[sd]i|bp|word ptr \[.*\])$'
    if count(a,W)>count(b,W): H.append('CLAMP: a 16-bit compare that ours lacks: setter taking const unsigned short & with a local copy of the max: setMax(v); setCur(m) (rule 201)')
    vp=r'^mov \[e\w\w\], (?:0x7[4-9a-f]\w{4}|X)$'
    if k.startswith('??1') and count(a,vp)<count(b,vp): H.append('NODTOR: the original destructor stores no vtable: it is compiler-generated: declare NO destructor in this class (526D40)')
    ex=[x for x in da if re.match(r'mov byte ptr \[es?p?.*\], \w+$',x)]
    if any(re.match(r'mov R, R$',x) for x in more) and not any(re.match(r'mov R, R$',x) for x in less): H.append('COPY: extra mov R, R in the original: a float moved as bits: float field or *(float *)&dst = *(float *)&src; or the function returns that value (int, not void); or a second variable started from it (rule 200)')
    return kd,n,H or ['OTHER: extra in original: '+' ; '.join(more[:4])+' | extra in ours: '+' ; '.join(less[:4])]
if __name__=='__main__':
    only={x.upper() for x in sys.argv[1:]}; C=collections.Counter(); S=collections.Counter(); out=[]
    for l in open(t.H+'/w/sorted.tsv'):
        p=l.rstrip('\n').split('\t'); h,size,src=p[0],int(float(p[2])),p[5]
        if only and h not in only: continue
        try: kd,n,H=hints(h,size,src)
        except Exception as e: kd,n,H='ERROR',0,[repr(e)[:80]]
        out.append((n,h,size,kd,' || '.join(H),os.path.relpath(src,t.H)))
        for x in H: k=re.split(r'[: ]',x)[0]; C[k]+=1; S[k]+=size
        if only: print(h,size,kd,n,'\n   '+'\n   '.join(H))
    if not only:
        out.sort(); open(t.H+'/w/classes.tsv','w').write(''.join('%s\t%d\t%s\t%d\t%s\t%s\n'%(h,s,k,n,x,f) for n,h,s,k,x,f in out))
        for k,v in C.most_common(): print('%-9s %3d functions %6d B'%(k,v,S[k]))
