"""ehread.py HEX:SIZE [SOURCE.cpp] : exception map (locals with destructors) of an original function, next to ours when a source is given.
   ehread.py --scan              : check every near miss of w/sorted.tsv, list those whose map differs -> w/eh.tsv
One line per state: number, state after unwinding (= what it is nested in), what the cleanup destroys.  States are numbered in the order in
which the objects are built, so a wrong order, a missing local or a missing temporary shows directly."""
import sys,os,struct,re
import ctrace as t,variants as V
import capstone,mcheck
MD=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); SEC=mcheck.sections(mcheck.ORIG); MAGIC=0x19930520
NAMES={}
for l in open(t.H+'/../../config/manifest.tsv',errors='replace'):
    p=l.rstrip('\n').split('\t')
    if len(p)>4 and p[0] in('func','stub'): NAMES.setdefault(int(p[2],16),p[4])
def rd(va,n): return mcheck.read_bytes(mcheck.ORIG,SEC,va,n)
class Exe:
    def insns(s,at,n=160): return list(MD.disasm(rd(at,n),at))
    def dword(s,at): return struct.unpack('<I',rd(at,4))[0]
    def val(s,i): m=re.search(r'0x([0-9a-f]+)$',i.op_str); return int(m[1],16) if m else 0
    def add(s,p,k): return p+k
    def name(s,p): return '%X %s'%(p,NAMES.get(p,''))
class Obj:   # addresses are (section, offset); relocations are followed through symbols
    def __init__(s,path):
        d=s.d=open(path,'rb').read(); n,_,so,ns,oh=struct.unpack_from('<HIIIH',d,2); st=so+18*ns
        s.S=[struct.unpack_from('<8sIIIIIIHHI',d,20+oh+40*i) for i in range(n)]; s.sy={}; i=0
        while i<ns:
            r=d[so+18*i:so+18*i+18]; v,sec,ty,cl,aux=struct.unpack_from('<IhHBB',r,8)
            nm=r[:8].rstrip(b'\0') if r[:4]!=b'\0'*4 else d[st+struct.unpack_from('<I',r,4)[0]:d.index(b'\0',st+struct.unpack_from('<I',r,4)[0])]
            s.sy[i]=(nm.decode(),v,sec,ty); i+=1+aux
        s.R={}
        for k,x in enumerate(s.S,1):
            for j in range(x[7]): a,b,c=struct.unpack_from('<IIH',d,x[5]+10*j); s.R[(k,a-x[2])]=b
        s.fn={nm:(sec,v) for nm,v,sec,ty in s.sy.values() if ty==0x20 and sec>0}
    def raw(s,at,n): x=s.S[at[0]-1]; return s.d[x[4]+at[1]:min(x[4]+at[1]+n,x[4]+x[3])]
    def insns(s,at,n=160): return list(MD.disasm(s.raw(at,n),at[1]))
    def sym(s,sec,off):
        if (sec,off) not in s.R: return None
        nm,v,se,ty=s.sy[s.R[(sec,off)]]; a=struct.unpack_from('<i',s.raw((sec,off),4))[0]; return (se,v+a) if se>0 else nm
    def dword(s,at): r=s.sym(*at); return r if r is not None else struct.unpack('<I',s.raw(at,4))[0]
    def add(s,p,k): return (p[0],p[1]+k)
    def name(s,p):
        if isinstance(p,str): return p
        return next((nm for nm,q in s.fn.items() if q==p),str(p))
def tgt(x,at,i):     # operand address of a push/mov/jmp/call
    if isinstance(x,Exe): return x.val(i)
    for o in range(1,i.size):
        r=x.sym(at[0],i.address+o)
        if r is not None: return r
    m=re.search(r'0x([0-9a-f]+)$',i.op_str); return (at[0],int(m[1],16)) if m and i.mnemonic in('jmp','call') else None
def ehmap(x,at):
    """None: no exception frame; else [(toState, text)]"""
    I=x.insns(at,64); h=None
    for k,i in enumerate(I[:14]):
        if i.mnemonic=='ret': break
        if i.mnemonic=='push' and i.op_str in('-1','0xffffffff'):
            for j in I[k+1:k+4]:
                if j.mnemonic=='push' and j.size==5: h=tgt(x,at,j); break
            break
    if not h or isinstance(h,str): return None
    i=x.insns(h,16)
    if not i or i[0].mnemonic!='mov': return None
    fi=tgt(x,h,i[0])
    if x.dword(fi)!=MAGIC: return None
    n=x.dword(x.add(fi,4)); um=x.dword(x.add(fi,8)); tr=x.dword(x.add(fi,12)); out=[]
    for k in range(n):
        e=x.add(um,8*k); to=struct.unpack('<i',struct.pack('<I',x.dword(e)))[0]; a=x.dword(x.add(e,4)); tx='(nothing)'
        if a!=0:
            tx=''
            for j in x.insns(a,40):
                if j.mnemonic in('jmp','call'): g=tgt(x,a,j); tx+=' -> '+x.name(g); 
                elif j.mnemonic!='ret': tx+=' '+j.mnemonic+' '+j.op_str.replace('dword ptr ','')+';'
                if j.mnemonic in('jmp','ret'): break
        out.append((to,tx.strip()))
    return out+[('try',tr)] if tr else out
def ours(src,size,h):
    i=src.rfind('/match'); folder=src[:i+1]+src[i+1:].split('/')[0] if i>=0 else t.H; o=t.H+'/w/eh_%d.obj'%os.getpid(); zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\')
    r=t.cc(zp(src),zp(o),list(dict.fromkeys(t.vc5.flags_for(src)))+['/Iinclude'],cwd=folder,cl=t.vc5.CL)
    if r.returncode: return 'NOCOMPILE',None
    fs=V.obj(o); w=V.orig(h,size); best=None
    for k,c in fs.items():
        try: d=V.cmp(w,c)[0]
        except ValueError: continue
        if best is None or d<best[0]: best=(d,k)
    x=Obj(o); os.remove(o)
    if not best or best[1] not in x.fn: return 'NOFUNC',None
    return best[1],ehmap(x,x.fn[best[1]])
def slot(tx): return 'arg' if re.search(r'\[ebp \+',tx) else 'member' if 'add ecx' in tx else 'local' if 'lea ecx' in tx else 'ptr'
def shape(m): return None if m is None else [(a,slot(b) if a!='try' else b) for a,b in m]
def show(m):
    if m is None: print('   no exception frame'); return
    for k,(a,b) in enumerate(m): print('   %2s -> %-3s %s'%(k,a,b))
if __name__=='__main__':
    if sys.argv[1]=='--scan':
        out=open(t.H+'/w/eh.tsv','w'); n=c=0
        for l in open(t.H+'/w/sorted.tsv'):
            p=l.rstrip('\n').split('\t'); h,size,src=p[0],int(float(p[2])),os.path.abspath(p[5]); a=ehmap(Exe(),int(h,16))
            try: k,b=ours(src,size,h)
            except Exception as e: k,b='ERROR '+str(e)[:60],None
            if a is None and b is None: continue
            n+=1; v='ok' if shape(a)==shape(b) else 'NOFRAME-OURS' if b is None else 'NOFRAME-ORIG' if a is None else 'COUNT %d/%d'%(len(a),len(b)) if len(a)!=len(b) else 'ORDER'
            if b is None and (k.startswith('NO') or k.startswith('ERR')): v=k
            c+=v!='ok'; out.write('\t'.join([h,v,p[3],p[2],src])+'\n')
            if v!='ok': print(h,size,v,p[3],os.path.relpath(src,t.H),flush=True)
        print('%d functions with an exception frame, %d differ'%(n,c))
    else:
        h,s=sys.argv[1].split(':'); print('original'); show(ehmap(Exe(),int(h,16)))
        if len(sys.argv)>2: k,m=ours(os.path.abspath(sys.argv[2]),int(s),h); print('ours',k); show(m)
