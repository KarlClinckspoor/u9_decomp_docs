"""operands.py HEX FILE.cpp [--all] : what the text comparison cannot see, for every instruction pair that lines up (also part of quick.py and mq.py).
Works on unfinished functions too: lines that do not line up are left out and counted.
  CONST    a literal of ours (float, string, static table) has other contents than the original's bytes at that address
  BYTES    same text, other bytes: a number or offset without an address in it (0x7f0000 against 0x7fffff prints alike), a longer encoding
  BRANCH   a jump that goes to another instruction         TABLE  a switch table entry or index byte that differs
  SPLIT    one symbol of ours stands for two addresses of the original
Notes (not counted, a row decides): NAME the address in a symbol's name is not the one the original uses; SAME two symbols of ours, one address.
--all also lists every symbol with the original address it stands for."""
import sys,os,re,struct,bisect,collections
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import ctrace as t,mcheck,capstone
MD=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); MD.detail=True; SEC=mcheck.sections(mcheck.ORIG); X86=capstone.x86
def rd(a,n):
    try: return mcheck.read_bytes(mcheck.ORIG,SEC,a,n)
    except Exception: return None
def coff(path):
    d=open(path,'rb').read(); n,_,so,ns,oh=struct.unpack_from('<HIIIH',d,2); st=so+18*ns; S=[]; Y={}; i=0
    for q in range(n):
        o=20+oh+40*q; sz,raw,rp,_,nr=struct.unpack_from('<IIIIH',d,o+16); ch,=struct.unpack_from('<I',d,o+36)
        S.append((d[raw:raw+sz] if raw and not ch&0x80 else b'\0'*sz,{r[0]:r[1:] for r in (struct.unpack_from('<IIH',d,rp+10*k) for k in range(nr))},ch))
    while i<ns:
        b=d[so+18*i:so+18*i+18]; v,sec,ty,cl,aux=struct.unpack_from('<IhHBB',b,8); p,=struct.unpack_from('<I',b,4)
        Y[i]=((b[:8].rstrip(b'\0') if b[:4]!=b'\0'*4 else d[st+p:d.index(b'\0',st+p)]).decode('latin-1'),v,sec,ty,cl); i+=1+aux
    return S,Y
def own(nm):   # address in the symbol's own identifier, not in a class name: f4cab60, g_7abcd8, FUN_004cab60
    if nm.startswith('??') or nm.startswith(('$','__real')): return None
    for w in nm.lstrip('?_@').split('@')[0].split('_'):
        m=re.fullmatch(r'(?:[A-Za-z]*?|0x)(?:00)?([4-9a-bA-B][0-9A-Fa-f]{5})',w)
        if m and re.search(r'\d',m[1]): return int(m[1],16)
def tgt(i):
    return i.operands[0].imm&0xffffffff if i.mnemonic[0]=='j' and i.operands and i.operands[0].type==X86.X86_OP_IMM else None
def check(h,size,obj,name,A,B,m):
    """(faults, notes, symbols): A, B, m = the texts and the matcher from variants.cmp; faults = [(index in the original, text)]"""
    va=int(h,16); S,Y=coff(obj); f=next((y for y in Y.values() if y[0]==name and y[2]>0 and y[3]==0x20),None)
    if not f: return [(0,'operands.py: %s is not in the object'%name)],[],{}
    raw,rel,_=S[f[2]-1]; base=f[1]; I=list(MD.disasm(rd(va,size),va))[:len(A)]; J=[]
    for y in MD.disasm(raw[base:],0):
        J.append(y)
        if len(J)==len(B): break
    M={}
    for a,b,k in m.get_matching_blocks():
        for q in range(k): M[b+q]=a+q
    ia={x.address:q for q,x in enumerate(I)}; ja={y.address:q for q,y in enumerate(J)}; F=[]; N=[]; use=collections.defaultdict(lambda:collections.defaultdict(list)); tabs=[]; done=set(); fixed=set()
    for q,y in enumerate(J):
        if q not in M or M[q]>=len(I): continue
        k=M[q]; x=I[k]; tx,ty=tgt(x),tgt(y); ro=[o for o in range(y.address,y.address+y.size) if base+o in rel]
        if ty is not None and not ro:
            a,b=ia.get(tx),ja.get(ty)
            if a is not None and (b in M and M[b]!=a or b is None or len(A)==len(B) and b not in M and b!=a): F.append((k,'BRANCH #%d %s: original goes to #%d, ours to %s'%(k,x.mnemonic,a,'#%d'%M[b] if b in M else '#%d of ours'%b if b is not None else 'code behind the end')))
            continue
        if x.size!=y.size: F.append((k,'BYTES #%d %s: %d bytes, ours %d (another encoding)'%(k,A[k],x.size,y.size))); continue
        bx,by=bytearray(x.bytes),bytearray(y.bytes)
        for o in ro: bx[o-y.address:o-y.address+4]=by[o-y.address:o-y.address+4]=b'\0'*4
        if bx!=by: F.append((k,'BYTES #%d %s: original %s %s, ours %s %s'%(k,A[k],x.mnemonic,x.op_str,y.mnemonic,y.op_str)))
        for o in ro:
            si,typ=rel[base+o]; s=Y[si]; off=o-y.address; a,=struct.unpack_from('<i',x.bytes,off); b,=struct.unpack_from('<i',y.bytes,off)
            if s[0] in ('__except_list','___except_list'): continue
            if typ==0x14: a=(x.address+off+4+a-b)&0xffffffff
            elif typ==6: a=(a-b)&0xffffffff
            else: continue
            if s[2]==f[2] and typ==6: tabs.append((k,(a+b)&0xffffffff,s[1]+b-base,x.mnemonic)); continue
            use[s[0]][a].append(k)
            if s[2]>0 and not S[s[2]-1][2]&0x20 and (si,a) not in done and not s[0].startswith(('??_7','??_R','__ehfuncinfo')):
                done.add((si,a)); D,dr,ch=S[s[2]-1]; mem=[z for z in x.operands if z.type==X86.X86_OP_MEM]
                nx=min([z[1] for z in Y.values() if z[2]==s[2] and z[1]>s[1]] or [len(D)])
                own_=D[s[1]:nx]; w=mem[0].size if x.mnemonic[0]=='f' and mem else 0
                if w and not (mem[0].mem.index and len(own_)-w>=4): own_=own_[:w]
                elif s[0].startswith(('??_C@','$SG')): own_=own_[:own_.find(b'\0')+1]
                else:
                    z=len(own_)
                    while z and len(own_)-z<3 and not own_[z-1]: z-=1
                    own_=own_[:z]
                lit=s[0].startswith(('??_C@','$','__real@'))
                if not lit and not any(own_): continue          # `int g_table[4];` with a row: a stand-in, no claim about the contents
                fixed.add(s[0]); th=rd(a,len(own_)) if own_ else own_
                if th is None: 
                    if any(own_): F.append((k,'CONST #%d %s: %s has contents, the original address %06X has none in the file'%(k,A[k],s[0],a)))
                    continue
                own_,th=bytearray(own_),bytearray(th)
                for z in dr:
                    if s[1]<=z<nx: own_[z-s[1]:z-s[1]+4]=th[z-s[1]:z-s[1]+4]
                if own_!=th:
                    z=next(i for i in range(len(own_)) if own_[i]!=th[i]); v=lambda c:'%r'%struct.unpack('<f' if w==4 else '<d',c)[0] if w in (4,8) and len(c)==w else repr(bytes(c[z&~3:][:24]))
                    F.append((k,'CONST #%d %s: %s = %s, the original has %s at %06X%s'%(k,A[k],s[0][:50],v(own_),v(th),a,'' if w else '+%x'%(z&~3))))
    ends=sorted({z[1] for z in tabs})
    for k,a,b,mn in tabs:
        L=min([z for z in ends if z>a] or [a+0x400])-a; bad=[]; N_=None
        for q in range(k-1,max(-1,k-9),-1):                 # cmp r, N ; ja: the table has N + 1 entries
            g=re.match(r'cmp \S+, (0x[0-9a-f]+|\d+)$','%s %s'%(I[q].mnemonic,I[q].op_str)) if mn!='jmp' else None
            if g: N_=int(g[1],0)+1; break
        if mn=='jmp':
            for o in range(0,L-3,4):
                u=rd(a+o,4); r=rel.get(base+b+o); u=u and struct.unpack('<I',u)[0]
                if u not in ia or not r: break
                v=ja.get(Y[r[0]][1]-base+struct.unpack_from('<i',raw,base+b+o)[0])
                if v in M and M[v]!=ia[u] or v is None: bad.append('%d: #%d, ours %s'%(o//4,ia[u],'#%d'%M[v] if v in M else '?'))
        elif L<0x400 or mn in ('mov','movzx','xor'):
            Z=min(L,N_ or L); x,y=rd(a,Z) or b'',raw[base+b:base+b+Z]
            if N_ or L<0x400: bad=['byte %d: %d, ours %s'%(z,x[z],y[z] if z<len(y) else 'none') for z in range(len(x)) if z>=len(y) or x[z]!=y[z] and (N_ or not {x[z],y[z]}&{0xcc,0x90})]
            else: N.append('TABLE #%d: length of the byte table at %06X unknown, not compared'%(k,a))
        if bad: F.append((k,'TABLE #%d: %d entries differ: %s'%(k,len(bad),'; '.join(bad[:6]))))
    inv=collections.defaultdict(set)
    for s,c in use.items():
        for a in c: inv[a].add(s)
        if len(c)>1: q=max(c,key=lambda a:len(c[a])); F+=[(c[a][0],'SPLIT %s stands for %06X, but for %06X at #%s'%(s[:60],q,a,', #'.join(map(str,c[a][:4])))) for a in c if a!=q and s not in fixed]     # one literal of ours for two equal ones of the original: no fault
        elif own(s) and own(s) not in c: N.append('NAME %s: the original uses %06X (#%d)'%(s[:70],list(c)[0],list(c.values())[0][0]))
    N+=['SAME address %06X for %s'%(a,', '.join(sorted(x[:50] for x in s))) for a,s in inv.items() if len(s)>1]
    return sorted(F),N,use
def main():
    import quick as Q,rowpick as R
    a=[x for x in sys.argv[1:] if x[:2]!='--']
    if len(a)!=2: sys.exit(__doc__)
    h=a[0].upper().lstrip('0'); size=Q.size_of(h); ob=t.H+'/w/op_%d.obj'%os.getpid(); r=Q.comp(a[1],ob,R.flags(a[1]))
    if r.returncode: sys.exit('compile failed:\n'+r.stdout[-900:])
    b=Q.best(h,size,ob,a[1]); n,k,c,A,B,m=b; F,N,use=check(h,size,ob,k,A,B,m); os.remove(ob)
    print('%s: %d of %d instructions differ and are not looked at; %d operand faults'%(k,n,len(A),len(F)))
    for x in F: print('  '+x[1])
    for x in N: print('  note: '+x)
    if '--all' in sys.argv:
        for s,q in sorted(use.items(),key=lambda z:min(z[1])): print('  %s %s'%(' '.join('%06X(%d)'%(a,len(v)) for a,v in sorted(q.items())),s))
if __name__=='__main__': main()
