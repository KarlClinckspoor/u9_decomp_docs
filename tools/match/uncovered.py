"""Classify .text bytes (below the CRT) that no index row covers: switch tables, unindexed functions
(16-aligned code runs, mostly unreferenced dead code), other. Writes nothing; prints a summary. 2026-12-16."""
import sys,json,struct,collections,bisect; sys.path.insert(0,'.'); import mcheck,capstone,fnindex
from progress import CRT_START
s=mcheck.sections(mcheck.ORIG); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
ix=fnindex.load(); t=[x for x in s if x[0]=='.text'][0]; T0=t[2]; TB=mcheck.read_bytes(mcheck.ORIG,s,T0,CRT_START-T0)
cov=bytearray(len(TB))
for va,e in ix.items():
    if T0<=va<CRT_START:
        a=va-T0; cov[a:a+e['size']]=b'\1'*min(e['size'],len(TB)-a)
starts=sorted(v for v,e in ix.items() if e['grouping']!='eh')
def prev_fn(a):
    k=bisect.bisect_right(starts,a)-1; return starts[k] if k>=0 else None
cat=collections.Counter(); cb=collections.Counter(); ex=collections.defaultdict(list)
p=0
while p<len(TB):
    if cov[p] or TB[p] in (0xcc,0x90): p+=1; continue
    q=p
    while q<len(TB) and not cov[q]: q+=1
    pf=prev_fn(T0+p); pe=pf+ix[pf]['size'] if pf else 0
    r=p
    FILL=(b'\x8b\xff',b'\x8d\x49\x00',b'\x8d\x64\x24\x00',b'\x8d\xa4\x24\x00\x00\x00\x00',b'\x8d\x9b\x00\x00\x00\x00',b'\x90',b'\xcc')
    while r<q:
        f=next((x for x in FILL if TB[r:r+len(x)]==x),None)
        if f: r+=len(f); continue
        a=T0+r
        if a%4==0 and r+4<=q and pf and pf<=struct.unpack_from('<I',TB,r)[0]<pe:
            k='switch table'; n=0
            while r+4<=q and pf<=struct.unpack_from('<I',TB,r)[0]<pe: r+=4; n+=4
            while r<q and TB[r]<0x40 and not (T0+r)%16==0: r+=1; n+=1          # byte index table
        elif a%16==0:
            e=r
            while e<q and not (TB[e]==0xcc and (e+1>=q or TB[e+1] in (0xcc,0x90))): e+=1
            k='unindexed function' if a!=pe else 'unindexed function (no padding)'; n=e-r; ex2=(hex(a),n); r=e
        elif a==pe and TB[r] in (0xc3,0xc2):
            k='index end 1 insn short (ret)'; n=3 if TB[r]==0xc2 else 1; r+=n
        else:
            e=r
            while e<q and (T0+e)%16 and TB[e] not in (0xcc,): e+=1
            k='other'; n=e-r; r=e
        cat[k]+=1; cb[k]+=n; ex[k].append((hex(a),n,hex(pf) if pf else None))
    p=q
for k in cat: print(f"{k:34s} {cat[k]:5d} runs {cb[k]:9,d} B  e.g. {ex[k][:4]}")
json.dump(ex,open('uncovered.json','w'))
