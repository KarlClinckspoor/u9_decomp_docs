import sys
from xr import *
a,b=int(sys.argv[1],16),int(sys.argv[2],16)
for x,t in zip(A,T):
    if a<=x<b: print('%s%x %s'%('>' if x in calls else '*' if x in jmps else ' ',x,t.replace('DWORD PTR ','').replace('   ',' ')))
