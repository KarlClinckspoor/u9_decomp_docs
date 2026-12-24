"""dd.py HEX... : differences left (- original, + ours), pick list and source body, from the last sortmiss run"""
import sys,re,variants as V,ctrace as t
R={l.split('\t')[0]:l.rstrip('\n').split('\t') for l in open(t.H+'/w/sorted.tsv')}
for h in sys.argv[1:]:
    r=R[h.upper()]; o=V.orig(h,int(r[2])); best=None
    for k,c in V.obj(t.H+'/w/log/%s.obj'%h.upper()).items():
        try: d=V.cmp(o,c)
        except ValueError: continue
        if best is None or d[0]<best[0]: best=d
    print('=====',h,r[2],'B',r[3],r[4],'\n  picks',r[6][:420]); a,b=best[3],best[4]
    for g,i1,i2,j1,j2 in best[5].get_opcodes():
        if g!='equal': print('  @%d'%i1,'| '.join(a[max(0,i1-1):i1]),'\n     -',' ; '.join(a[i1:i2])[:260],'\n     +',' ; '.join(b[j1:j2])[:260])
    print('  src',r[5].split('u9exe/')[-1])
