import sys,re,variants as V,ctrace as t
"""temps.py HEX: temporaries in order (reg, whether it moved the cycle), for the best matching function"""
for h in sys.argv[1:]:
    segs=open(t.H+'/w/log/%s.log'%h.upper()).read().split('FUNC\n')[1:]
    for i,s in enumerate(segs):
        T=re.findall(r'TEMP (\w+) from (\w+) ro=(\w+) want=(\S+)',s.split('RESET\n')[-1]); print(h,i,' '.join(x[0]+{'435cf9':'','435db5':'*','435e22':'^','435e74':'!','435e87':'~','435eeb':'s'}.get(x[1],'?') for x in T))
