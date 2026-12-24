import re,collections,bisect
L=[l for l in open('c2.lst').read().split('\n') if re.match(r' +[0-9a-f]+:\t',l)]
A=[int(l.split(':')[0],16) for l in L]; T=[l.split(':\t',1)[1] for l in L]
calls=collections.defaultdict(list); jmps=collections.defaultdict(list)
for a,t in zip(A,T):
    m=re.match(r'(\w+) +0x([0-9a-f]+)$',t)
    if m:
        (calls if m[1]=='call' else jmps)[int(m[2],16)].append(a)
starts=sorted(calls)
def fn(a):
    i=bisect.bisect_right(starts,a)-1
    return starts[i] if i>=0 else 0
