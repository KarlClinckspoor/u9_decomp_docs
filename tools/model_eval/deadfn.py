"""deadfn.py: split the unused code (index grouping dead/unindexed; maintainer yes 2026-12-23 to decompile it) into functions.
Follows branches and switch tables from each start; a function ends at a ret/jmp past every known target.
  deadfn.py test    same method on indexed functions: found size against index size
  deadfn.py apply   (after list) index/functions.tsv: one row per function instead of one per run; tables and import stubs = grouping deaddata
  deadfn.py list    model_eval/dead/functions.tsv: va size run kind(code/table/fill/asm/unsure) class-before class-after twins va-before va-after
Reads only."""
import csv,re,sys,os,collections,bisect,struct
from capstone import Cs,CS_ARCH_X86,CS_MODE_32
H=os.path.dirname(os.path.abspath(__file__)); U=H+'/..'; sys.path.insert(0,U+'/match'); import mcheck,fnindex
secs=mcheck.sections(mcheck.ORIG); T0=0x401000; TE=0x71a000
for s in secs:
    if s[0]=='.text': T0=s[2]
TB=mcheck.read_bytes(mcheck.ORIG,secs,T0,0x72e000-T0)
md=Cs(CS_ARCH_X86,CS_MODE_32); md.skipdata=False
rd=lambda a,n: TB[a-T0:a-T0+n]
FILL=(b'\x90',b'\xcc')
def func(a,lim):
    """(end of code, end incl. tables, ok) of the function at a; lim = first address not ours"""
    far=a; p=a; tabs=[]; ok=True
    while p<lim:
        if any(t<=p<e for t,e in tabs):
            p=max(e for t,e in tabs if t<=p<e); continue
        i=next(md.disasm(rd(p,16),p,1),None)
        if i is None: ok=False; break
        n=p+i.size; m=i.mnemonic; o=i.op_str
        if m[0]=='j' or m.startswith('loop'):
            if re.fullmatch(r'0x[0-9a-f]+',o):
                t=int(o,16)
                if a<=t<lim and (m!='jmp' or t<=far+0x4000 and t>n and t<lim and (t<=far or t%16)): far=max(far,t)
            elif x:=re.fullmatch(r'dword ptr \[(?:\w+\*4 \+ )(0x[0-9a-f]+)\]',o):
                t=int(x[1],16); e=t
                while e+4<=lim:
                    v=struct.unpack('<I',rd(e,4))[0]
                    if not a<=v<lim or any(e>=q for q,_ in tabs if q>t): break
                    far=max(far,v) if v<t else far; e+=4
                tabs.append((t,e))
        elif x:=re.search(r'^\w+, byte ptr \[\w+ \+ (0x[0-9a-f]+)\]',o):
            pass
        if m in('ret','jmp') and n>far: p=n; break
        p=n
    end=p; full=end
    for t,e in sorted(tabs):
        if full<=t<=full+24: full=e
    # byte index table directly behind the pointer table: small values up to the next fill
    if full>end:
        k=max(e-t for t,e in tabs)//4; q=full
        while q<lim and rd(q,1)[0]<k and rd(q,1)[0]!=0x90: q+=1
        full=q
    return end,full,ok
def mask(b):
    b=bytearray(b); i=0
    while i<len(b)-3:
        v=int.from_bytes(b[i:i+4],'little')
        if 0x400000<=v<0x1400000: b[i:i+4]=b'\0\0\0\1'; i+=4; continue
        if i and b[i-1] in(0xE8,0xE9) and (v<0x400000 or v>0xffc00000): b[i:i+4]=b'\0\0\0\2'; i+=4; continue
        i+=1
    return bytes(b)
def own_end(a,lim):
    e,f,ok=func(a,lim); return f if ok else 0
def apply():
    IDX=U+'/index/functions.tsv'; L=open(IDX,newline='').read().split('\n'); hdr=L[0].split('\t'); g=hdr.index('grouping')
    new=collections.defaultdict(list)
    for r in csv.DictReader(open(H+'/dead/functions.tsv'),delimiter='\t'): new[r['run']].append(r)
    out=[]; n=0
    for l in L:
        c=l.split('\t')
        if len(c)>g and re.fullmatch(r'[0-9A-F]{8}',c[0]) and c[g] in('dead','unindexed'):
            for r in new.pop(c[0],[]):          # no entry: the run lies inside a function joined from the run before
                a,s=int(r['va'],16),int(r['size']); d=list(c); d[0]=f'{a:08X}'; d[1]=f'{a+s-1:08X}'; d[2]=str(s)
                t=r['kind'] in('table','import'); d[g]='deaddata' if t else c[g]; d[3]=f"{r['kind'] if t else c[g]}_{a:06X}"; out.append('\t'.join(d)); n+=1
        else: out.append(l)
    assert not new,list(new)[:5]
    open(IDX,'w',newline='').write('\n'.join(out)); print('rows',n)
def main():
    if sys.argv[1]=='apply': return apply()
    if sys.argv[1]=='list' and '--again' not in sys.argv:   # it works from RUNS; on the split index it cuts functions with blocks behind tables (52C710)
        sys.exit('index/functions.tsv is already split per function: correct single rows in it and in model_eval/dead/functions.tsv by hand')
    IX=fnindex.load(); D=('dead','unindexed'); N=('eh','fragment','filler','thunk','deaddata')
    K=sorted(a for a,e in IX.items() if e['grouping'] not in D+N and a<TE); 
    if sys.argv[1]=='test':
        c=collections.Counter(); bad=[]
        for i,a in enumerate(K[:-1]):
            if 0x452cb0<=a<0x490d70: continue
            s=IX[a]['size']; e,f,ok=func(a,K[i+1]); k='same' if a+s in(e,f) else 'short' if f<a+s else 'long'; c[k]+=1
            if k!='same': bad.append((f'{a:X}',s,e-a,f-a,k))
        print(c); print(bad[:25]); return
    V={r[0]:r for r in csv.reader(open(H+'/asm_review/RESULT.tsv'),delimiter='\t')}
    mf={}
    for l in open(U+'/match/manifest.tsv',errors='replace'):
        c=l.rstrip('\n').split('\t')
        if c[0]=='func' and len(c)>4:
            m=re.match(r'\?(?:\?[0-9A-Z_]|\w+@)(\w+)@@[A-Z]',c[4]); mf[int(c[2],16)]=m[1] if m else '-'
    kn=collections.defaultdict(list)
    for a in K:
        if IX[a]['size']>=6: kn[mask(rd(a,IX[a]['size']))].append(a)
    out=[]
    for a,e in sorted(IX.items()):
        if e['grouping'] not in D: continue
        v=V.get(f'{a:08X}',['']*6)[3]; lim=a+e['size']; p=a
        i=bisect.bisect(K,a)-1; own=own_end(K[i],K[i+1] if i+1<len(K) else TE) if i>=0 else 0   # tables of the matched function in front
        if own>a: out.append((a,min(own,lim)-a,a,'table')); p=min(own,lim)
        while p<lim:
            q=p
            while q<lim and rd(q,1) in FILL: q+=1
            if q>=lim: break
            p=q
            if v=='HAND': out.append((p,lim-p,a,'asm')); break
            if v=='UNSURE': out.append((p,lim-p,a,'unsure')); break
            if p%16:                                   # next table of the function in front, behind an alignment filler
                q=p
                for x in (b'\x8d\x49\x00',b'\x8b\xff'):
                    if rd(q,len(x))==x: q+=len(x)
                while q+4<=lim and T0<=struct.unpack('<I',rd(q,4))[0]<TE: q+=4
                while q<lim and q%16: q+=1
                out.append((p,q-p,a,'table')); p=q; continue
            w=[struct.unpack('<I',rd(k,4))[0] for k in range(p,min(lim-3,p+8),4)]
            if w and all(T0<=x<TE for x in w):
                q=p
                while q+4<=lim and T0<=struct.unpack('<I',rd(q,4))[0]<TE: q+=4
                while q<lim and q%16 : q+=1
                out.append((p,q-p,a,'table')); p=q; continue
            c,f,ok=func(p,lim); im=rd(p,2)==b'\xff\x25'
            if ok and not im and f>c:                     # the function's own switch tables: data, not part of its size (D2h 544ED0)
                out.append((p,c-p,a,'code')); q=c
                while q<f and (rd(q,1) in FILL or rd(q,3)==b'\x8d\x49\x00' or rd(q,2)==b'\x8b\xff'): q+=3 if rd(q,3)==b'\x8d\x49\x00' else 2 if rd(q,2)==b'\x8b\xff' else 1
                out.append((q,f-q,a,'table'))
            else: out.append((p,f-p,a,'table' if not ok else 'import' if im else 'code'))
            p=max(f,p+1)
    # a function cut by a run boundary (562B20, 5E96F0): does not end in ret/jmp -> follow it over the next runs, drop the pieces it covers
    J=[]; skip=0
    for p,n,r,k in sorted(out):
        if p<skip: J.append((p,-1,r,k)); continue
        if k=='code':
            I=list(md.disasm(rd(p,n),p)); i=bisect.bisect(K,p)
            if I and I[-1].mnemonic not in('ret','jmp'):
                e,f,ok=func(p,K[i] if i<len(K) else TE)
                if ok and e>p+n: print(f'joined {p:X}: {n} -> {e-p}'); n=e-p; skip=e
        J.append((p,n,r,k))
    out=J
    os.makedirs(H+'/dead',exist_ok=True); st=collections.defaultdict(lambda:[0,0])
    with open(H+'/dead/functions.tsv','w') as o:
        o.write('va\tsize\trun\tkind\tclass_before\tclass_after\ttwins\tbefore\tafter\n')
        for p,n,r,k in out:
            if n<0: continue
            i=bisect.bisect(K,p); b=K[i-1] if i else 0; x=K[i] if i<len(K) else 0; st[k][0]+=1; st[k][1]+=n
            o.write(f"{p:08X}\t{n}\t{r:08X}\t{k}\t{mf.get(b,'?')}\t{mf.get(x,'?')}\t{','.join('%X'%t for t in kn.get(mask(rd(p,n)),[])[:4])}\t{b:X}\t{x:X}\n")
    print({k:tuple(v) for k,v in st.items()}, 'not on a 16-byte start:',sum(p%16>0 for p,_,_,k in out if k=='code'))
main()
