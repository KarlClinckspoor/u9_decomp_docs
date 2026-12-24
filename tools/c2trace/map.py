import re,collections
d=open('../../toolchain/msvc5-sp3/BIN/C2.EXE','rb').read()
# section file->va
secs=[(0x401000,0x600,0x8beff),(0x48d000,0x8c600,0xa1c),(0x48e000,0x8d200,0x10400)]
def va(o):
    for v,f,n in secs:
        if f<=o<f+n: return v+o-f
names={}
for m in re.finditer(rb'E:\\utc\\src\\\\[ -~]+\.c\0',d): names[va(m.start())]=m.group()[:-1].decode().split('\\')[-1]
ref=collections.defaultdict(list); L=open('c2.lst').read().split('\n')
for i,l in enumerate(L):
    for h in re.findall(r'0x([0-9a-f]{6})\b',l):
        h=int(h,16)
        if h in names:
            a=int(l.split(':')[0],16)
            ln=[int(x.split()[-1],16) for x in L[max(0,i-3):i+3] if re.search(r'push +0x[0-9a-f]{1,4}$',x)]
            ref[names[h]].append((a,ln))
for n,v in sorted(ref.items(),key=lambda x:x[1][0]): print('%-12s %3d refs %x-%x lines %s'%(n,len(v),v[0][0],v[-1][0],[x[1] for x in v][:6]))
