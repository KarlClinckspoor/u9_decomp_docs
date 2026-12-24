"""vftsize.py [--fix]: manifest vtable rows that are longer than the run of code pointers at that address (they hide constants after the vtable)"""
import sys,os,struct
M=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','match'); os.chdir(M); sys.path.insert(0,M); import mcheck
s=mcheck.sections(mcheck.ORIG); L=open('manifest.tsv').read().split('\n'); n=0
for i,l in enumerate(L):
    r=l.split('\t')
    if len(r)<5 or r[0]!='bss' or not r[4].startswith('??_7') or not r[3].isdigit() or int(r[3])<=4: continue
    b=mcheck.read_bytes(mcheck.ORIG,s,int(r[2],16),int(r[3]))
    if not b or len(b)<int(r[3]): continue
    k=0
    while k+4<=len(b) and 0x401000<=struct.unpack_from('<I',b,k)[0]<0x740000: k+=4
    if 4<=k<int(r[3]):
        n+=1; print(r[2],r[4][:50],r[3],'->',k); r[3]=str(k); L[i]='\t'.join(r)
if '--fix' in sys.argv: open('manifest.tsv','w').write('\n'.join(L))
print(n,'rows')
