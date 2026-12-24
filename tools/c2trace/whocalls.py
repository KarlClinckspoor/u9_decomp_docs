"""whocalls.py HEX [--ctx N] [--shape] : who calls or mentions an address in the original (callers.py does the same inside C2.EXE itself).
Lists every call/jmp to HEX and every place its address stands as a number (vtables, pointers, globals), with the function it is in and
whether that is matched. --ctx N: N instructions before and after each. --shape: groups the call sites by what stands around them
(constants masked): the rare shapes show which source form a macro or helper has."""
import sys,os,re,struct,bisect,collections
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import ctrace as t,mcheck,capstone,fnindex,rowpick as R
MD=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); SEC=mcheck.sections(mcheck.ORIG); LO,HI=0x401000,0x740000
def main():
    a=[x for i,x in enumerate(sys.argv[1:],1) if x[:2]!='--' and sys.argv[i-1]!='--ctx']
    if len(a)!=1: sys.exit(__doc__)
    va=int(a[0],16); ctx=int(sys.argv[sys.argv.index('--ctx')+1]) if '--ctx' in sys.argv else 0; ix=fnindex.load(); st=sorted(ix); done={}
    for l in open(R.MANIFEST,errors='replace'):
        c=l.rstrip('\n').split('\t')
        if c[0]=='func' and len(c)>4: done[int(c[2],16)]=c[4]
    def fn(p):
        i=bisect.bisect_right(st,p)-1; return st[i] if i>=0 and p<st[i]+ix[st[i]]['size'] else None
    ty={}; O=[]; T=collections.defaultdict(list)
    for nm,sz,b0,_ in SEC:
        b=mcheck.read_bytes(mcheck.ORIG,SEC,b0,sz) or b''
        if b0<=LO<b0+sz:
            for m in re.finditer(rb'[\xe8\xe9]|\x0f[\x80-\x8f]',b):
                e=m.end(); 
                if e+4<=len(b) and (b0+e+4+struct.unpack_from('<i',b,e)[0])&0xffffffff==va: O.append((b0+m.start(),'call' if m[0]==b'\xe8' else 'jump'))
        for m in re.finditer(re.escape(struct.pack('<I',va)),b): O.append((b0+m.start(),'number'))
    dis={}
    for p,k in sorted(O):
        f=fn(p); I=[]
        if f:
            if f not in dis: dis[f]=list(MD.disasm(mcheck.read_bytes(mcheck.ORIG,SEC,f,ix[f]['size']),f))
            I=dis[f]
        q=next((i for i,x in enumerate(I) if x.address<=p<x.address+x.size),None)
        if k!='number' and (q is None or I[q].address!=p): continue                # the bytes only look like a call
        tx=lambda i:'%s %s'%(I[i].mnemonic,I[i].op_str)
        if '--shape' in sys.argv and k=='call': T[' ; '.join(('>' if i==q else '')+re.sub(r'\b0x[0-9a-f]+|\b\d+\b','N',tx(i)) for i in range(max(0,q-2),min(len(I),q+3)))].append(p); continue
        print('%06X %-6s in %s %s%s'%(p,k,'%06X'%f if f else 'data','' if not f else done.get(f,'NOT MATCHED')[:80],'' if q is None or k=='call' else '   '+tx(q)))
        if ctx and q is not None: print('\n'.join('      %s%06X %s'%('>' if i==q else ' ',I[i].address,tx(i)) for i in range(max(0,q-ctx),min(len(I),q+ctx+1))))
    for s,p in sorted(T.items(),key=lambda z:-len(z[1])): print('%4d  %s   e.g. %s'%(len(p),s,' '.join('%06X'%x for x in p[:4])))
    print('%d calls, %d jumps, %d numbers'%tuple(sum(k==q for _,k in O) for q in ('call','jump','number')))
if __name__=='__main__': main()
