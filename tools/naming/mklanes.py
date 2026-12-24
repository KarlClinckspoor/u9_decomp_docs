"""mklanes.py KB: lanes in address order, whole classes together (a class goes where most of its source is). Constructors, thunks, stubs, assembly excluded where the name follows by itself."""
import json,sys,re,collections
D=json.load(open('db.json')); CAP=int(sys.argv[1])*1000; w=lambda h:min(len(D[h]['body'] or ''),9000)+260
ks=[k for k,r in D.items() if r['grp'] not in('thunk',) and r['body']]; conv=[k for k in ks if 'Conversation' in D[k]['cls'] or '65F880'<=k<'70E3FF']; ks=[k for k in ks if k not in set(conv)]
g=collections.defaultdict(list)
for k in ks: g[D[k]['cls'] or 'free:'+k].append(k)
order=[]
for c,v in g.items(): z=sorted(v); order.append((z[len(z)//2],v))
order.sort(); L=[[]]; s=0
for _,v in order:
    x=sum(map(w,v))
    if s+x>CAP and s: L.append([]); s=0
    L[-1]+=v; s+=x
o={'N%02d'%(i+1):sorted(v) for i,v in enumerate(L)}; o['NCV']=sorted(conv); json.dump(o,open('lanes.json','w'))
for n,v in o.items(): print(n,len(v),v[0],v[-1],sum(map(w,v))//1000,'KB',[c for c,_ in collections.Counter(D[k]['cls'] for k in v if D[k]['cls']).most_common(7)])
