import sys
from xr import *
for s in sys.argv[1:]:
    a=int(s,16); print(s,'callers',[hex(c)+' in '+hex(fn(c)) for c in calls[a]]); i=bisect.bisect_right(starts,a); e=starts[i] if i<len(starts) else 0
    print('   calls',sorted({T[k].split()[-1] for k in range(bisect.bisect_left(A,a),bisect.bisect_left(A,e)) if T[k].startswith('call')}),'end',hex(e))
