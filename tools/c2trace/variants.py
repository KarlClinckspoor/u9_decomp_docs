"""variants.py BASE.cpp HEX  : read w/V_*.cpp? -> compile each given file with trace; print picks for named LR count and a diff count vs the original."""
import sys,re,subprocess,difflib
import ctrace as t, capstone
sys.path.insert(0,t.H+'/../match'); import mcheck
import os
# review Dec 15 T1: compare addresses as ORIGINAL addresses instead of masking them all. Candidate relocations become
# markers that map (via manifest + extra .tsv rows) to the original VA of their symbol; the original keeps its literal
# address. An address with no row on either side still masks ('X'), as in mcheck; jump tables compare as SELF+offset.
# V_LOOSE=1 gives the old behaviour (every address and call target masked).
LOOSE=bool(os.environ.get('V_LOOSE'))
MARK={}; _nm=[0]; EXTRA=[]; _R={}
def _mark(tok):
    _nm[0]+=1; v=0x7E000000+_nm[0]*0x10; MARK[v]=tok; return v
def add_rows(paths):
    for q in paths:
        if q and os.path.exists(q) and q not in EXTRA: EXTRA.append(q); _R.clear()
def _rows():
    if not _R:
        man='manifest.tsv' if os.path.exists('manifest.tsv') else t.H+'/../match/manifest.tsv'
        s2v={}; ent=[]
        for f in EXTRA+[man]:
            for l in open(f,errors='replace'):
                c=l.rstrip('\n').split('\t')
                if len(c)>4 and c[0] in ('func','data','bss','stub'):
                    try: va=int(c[2],16); sz=int(c[3])
                    except ValueError: continue
                    s2v.setdefault(c[4],va); ent.append((va,sz,len(ent),c[0]))
        _R['s2v']=s2v; _R['res']=mcheck.Resolver(ent)
    return _R
ADR=re.compile(r'0x(?:[4-9a-f][0-9a-f]{5}|1[0-3][0-9a-f]{5}|7e[0-9a-f]{6})\b')
def _tok(v,base,n,side,data=True):
    if side=='c':
        if v in MARK:
            k=MARK[v]
            if k[0]=='SELF': return 'SELF%+d'%k[1]
            if k[1]=='__except_list': return '0'
            va=_rows()['s2v'].get(k[1])
            return '0x%x'%(va+k[2]) if va is not None else 'X'
        return '0x%x'%v if v<0x7E000000 and _rows()['res'].resolve_all(v) else 'X'   # a literal: same rule as the original
    r=_rows()['res'].resolve(v)
    if r and v-r[1]!=base: return '0x%x'%v                       # another row (a neighbour function passed to atexit)
    if data and base<=v<base+n+0x400: return 'SELF%+d'%(v-base)   # jump/index tables behind the code
    return '0x%x'%v if _rows()['res'].resolve_all(v) else 'X'
def norm(code,base,n,side=None):
    side=side or ('c' if base==0 else 'o')
    md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); o=[]; tot=n; lim=1<<40
    for i in md.disasm(code,base):
        if side=='c' and i.address-base>=lim: break   # our switch tables hold made-up addresses: their bytes sometimes read as `ret` (54F850: 41 or 76, 1 call in 13; 2026-12-23)
        s=i.mnemonic+' '+i.op_str
        if LOOSE:
            s=re.sub(r'^(call|j\w+) (0x\w+|\d+)$',r'\1 L',s); s=re.sub(r'0x(?:[4-9a-f][0-9a-f]{5}|1[0-3][0-9a-f]{5})\b','ADDR',s)
        else:
            m=re.match(r'^(call|j\w+) (0x\w+|\d+)$',s)
            if m:
                rel=int.from_bytes(bytes(i.bytes[-4:]),'little') if len(i.bytes)>=5 else None
                if side=='c' and rel in MARK: s=m[1]+' '+_tok(rel,0,0,'c')
                elif side=='o':
                    tg=int(m[2],0); s=m[1]+' '+('L' if base<tg<base+tot or (base==tg and m[1]!='call') else _tok(tg,base,tot,'o',False))
                else: s=m[1]+' L'
            else:
                s=ADR.sub(lambda q:_tok(int(q[0],16),base,tot,side),s)
        if side=='c' and i.mnemonic=='jmp':
            m=re.search(r'\*4 \+ SELF\+(\d+)\]',s)
            if m and int(m[1])>i.address-base: lim=min(lim,int(m[1]))
        o.append(s.strip()); n-=i.size
        if n<=0: break
    return o
def obj(path):
    r=subprocess.run(['objdump','-drz','-M','intel',path],capture_output=True,text=True).stdout; f={};cur=None;base={};rel={}
    lab={}
    for l in subprocess.run(['objdump','-t',path],capture_output=True,text=True).stdout.split('\n'):
        m=re.search(r'\(sec\s+(-?\d+)\).*?0x([0-9a-f]+) (\S+)$',l)
        if m: lab.setdefault(m[3],(int(m[1]),int(m[2],16)))
    for l in r.split('\n'):
        if l.startswith('Disassembly of section'): cur=None; continue   # $L labels only merge within one section
        m=re.match(r'[0-9a-f]+ <(.*)>:',l)
        if m:
            if not (m[1].startswith('$') and cur is not None): cur=f.setdefault(m[1],[])   # $L case labels belong to the function before them
            continue
        m=re.match(r' +([0-9a-f]+):\t((?:[0-9a-f]{2} )+)',l)
        if m and cur is not None:
            if not cur: base[id(cur)]=int(m[1],16)
            cur.append(bytes.fromhex(m[2]))
        m=re.match(r'\s+([0-9a-f]+): (dir32|DISP32)\s+(\S+)',l)
        if m and cur is not None: rel.setdefault(id(cur),[]).append((int(m[1],16),m[2],m[3]))
    out={}
    for k,v in f.items():
        b=bytearray(b''.join(v)); fb=base.get(id(v),0)
        for o,ty,sym in rel.get(id(v),[]):
            o-=fb
            if not 0<=o<=len(b)-4: continue
            add=int.from_bytes(b[o:o+4],'little',signed=True)
            if LOOSE:                            # old: relocated dwords -> 0x00800000+addend, masked like the original's addresses
                if ty=='dir32': b[o:o+4]=((0x00800000+add) & 0xffffffff).to_bytes(4,'little')
                continue
            if ty=='DISP32': tok=('SYM',sym,0)
            elif (sym.startswith('$L') or sym.startswith('.text')) and lab.get(sym,(None,))[0]==lab.get(k,(-9,))[0]:
                tok=('SELF',lab[sym][1]+add-fb)          # code labels of this function's section: jump tables
            elif sym.startswith('$L') or sym.startswith('.text'): tok=('SYM',sym,add)   # EH handler in another section: no row -> X
            else: tok=('SYM',sym,add)
            b[o:o+4]=_mark(tok).to_bytes(4,'little')
        out[k]=bytes(b)
    return out
def orig(hexva,size):
    s=mcheck.sections(mcheck.ORIG); return norm(mcheck.read_bytes(mcheck.ORIG,s,int(hexva,16),size),int(hexva,16),size,'o')
UNROWED=[0]
def cmp(o,code):
    c=norm(code,0,10**9,'c')
    e=[i for i,x in enumerate(c) if x.startswith('ret') or (x.startswith('jmp') and len(o) and o[-1].startswith('jmp'))]
    c=c[:max(e)+1] if e else c
    k=[i for i in range(len(c)-1) if c[i].startswith('ret') and c[i+1]=='nop']   # padding + EH funclet after the body
    if k and not any(x=='nop' for x in o): c=c[:k[0]+1]
    z=(lambda L:[x.replace('dword ptr ','') for x in L]) if not LOOSE else (lambda L:[re.sub(r'\[(0x[0-9a-f]+|ADDR|0)?\]','[A]',re.sub(r'^push (0|ADDR)$','push C',re.sub(r' [+-] (ADDR|0x0)\]',']',re.sub(r'(e..(?:\*\d)?) \+ ADDR',r'\1',x.replace('dword ptr ',''))))).replace(', ADDR',', C').replace(', 0',', C') if not re.search(r', 0x[0-9a-f]+$',x) else re.sub(r'\[(0x[0-9a-f]+|ADDR|0)?\]','[A]',x.replace('dword ptr ','')) for x in L])
    a,b=z(o),z(c); m=difflib.SequenceMatcher(None,a,b,autojunk=False)
    # A11: a symbol of ours with no row yet prints X; the original prints the address when IT has a row. Such a line
    # is not counted as a difference (try.py still checks it); UNROWED[0] says how many, so quick.py can say "add rows".
    n=0
    for g,i1,i2,j1,j2 in m.get_opcodes():
        if g=='replace':
            for i,j in zip(range(i1,i2),range(j1,j2)):
                if re.search(r'\bX\b',b[j]) and re.sub(r'\b0x[0-9a-f]{5,}\b','X',a[i])==b[j]: b[j]=a[i]; n+=1
    UNROWED[0]=n
    if n: m=difflib.SequenceMatcher(None,a,b,autojunk=False)
    return sum(max(i2-i1,j2-j1) for g,i1,i2,j1,j2 in m.get_opcodes() if g!='equal'),len(o),len(c),a,b,m
if __name__=='__main__':
    hx,size=sys.argv[1].split(':'); o=orig(hx,int(size))
    for f in sys.argv[2:]:
        import rowpick as R
        r=t.cc('w\\'+f,'w\\v.obj',R.flags(t.H+'/w/'+f)); fs=obj(t.H+'/w/v.obj') if not r.returncode else {}   # T9: rc checked
        if not fs: print(f,'COMPILE',r.stdout[-300:]); continue
        pool,_=R.pick(int(hx,16),int(size),fs,t.H+'/w/'+f); bb=R.best(o,pool,cmp)   # T11
        if not bb: print(f,'NOFUNC'); continue
        d,n1,n2,a,b,m=bb[3]; print(f,'diff',d,'insns',n1,n2)
        if d<=40 and len(sys.argv)<=4:
            for g,i1,i2,j1,j2 in m.get_opcodes():
                if g!='equal': print('   -',' ; '.join(a[i1:i2])); print('   +',' ; '.join(b[j1:j2]))
