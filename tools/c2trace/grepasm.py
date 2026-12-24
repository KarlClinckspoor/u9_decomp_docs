"""grepasm.py 'insn regex' 'insn regex' ...: find functions of the original containing this instruction sequence; marks matched ones with their source file"""
import re,sys,ctrace as t,mcheck,capstone,csv,glob,os
pats=[re.compile(p) for p in sys.argv[1:]]; s=mcheck.sections(mcheck.ORIG); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
src={}
rows=[l.rstrip('\n').split('\t') for l in open(t.H+'/../../config/manifest.tsv')]
n=0
for r in rows:
    if r[0]!='func' or not r[3].isdigit(): continue
    va=int(r[2],16)
    try: O=[(i.mnemonic+' '+i.op_str).strip() for i in md.disasm(mcheck.read_bytes(mcheck.ORIG,s,va,int(r[3])),va)]
    except Exception: continue
    for k in range(len(O)-len(pats)+1):
        if all(p.search(O[k+j]) for j,p in enumerate(pats)): print(r[2],r[3],r[4],'|',' ; '.join(O[max(0,k-2):k+len(pats)+2])); n+=1; break
    if n>14: break
