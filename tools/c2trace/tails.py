"""tails.py: near misses whose ORIGINAL has two identical endings (same registers, >=3 real instructions) - the source probably has one shared ending.
Also counts the same thing in our code: 'ours' lower than 'orig' = we did not share."""
import re,variants as V,ctrace as t,mcheck,capstone,rowpick as R
def tails(L):
    e=[i for i,x in enumerate(L) if x.startswith('ret')]; best=0
    for i in e:
        for j in e:
            if i<j:
                k=0
                while i-k>=0 and j-k>i and L[i-k]==L[j-k]: k+=1
                real=[x for x in L[i-k+1:i+1] if not re.match(r'(pop|ret|add esp|mov esp|leave|mov fs|mov dword ptr fs)',x)]
                best=max(best,len(real))
    return best
for l in open(t.H+'/w/sorted.tsv'):
    r=l.rstrip('\n').split('\t')
    if r[3] in('NOCOMPILE','TIMEOUT'): continue
    h,size=r[0],int(r[2]); s=mcheck.sections(mcheck.ORIG); va=int(h,16)
    md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); O=[(i.mnemonic+' '+i.op_str).strip() for i in md.disasm(mcheck.read_bytes(mcheck.ORIG,s,va,size),va)]
    a=tails(O); b=0
    try:
        o=V.orig(h,size); pool,_=R.pick(int(h,16),size,V.obj(t.H+'/w/log/%s.obj'%h),r[5]); best=R.best(o,pool,V.cmp)[3]; b=tails(best[4])   # T11
    except Exception as e: pass
    if a>=3: print('%s score %s %sB %s orig tail %d ours %d temps-src %s'%(h,r[1],r[2],r[3],a,b,r[5].split('u9exe/')[-1].split('trace/../')[-1]))
