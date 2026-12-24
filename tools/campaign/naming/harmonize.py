"""harmonize.py [--write]: one name per virtual slot and class family. Families: classes whose vtables share a function in the same slot, or parent and child.
The name most functions of the slot carry wins (the base class counts three times, only the changes approved in decisions.tsv are written). --write: naming/slots.tsv (used by apply.py)."""
import os,re,sys,collections
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H); import view,apply
N,C=apply.load(slots=False); vt={}; par={}; size={}
for l in open(H+'/../index/classes.tsv',encoding='utf-8'):
    r=l.rstrip('\n').split('\t')
    if len(r)>8 and r[0]!='class': vt[r[0]]={m[1]:m[2].lstrip('0') for m in re.finditer(r'(?:^|;)([0-9A-F]{3}):([0-9A-F]{8})',r[8])}; par[r[0]]=r[3]
def anc(c):
    s=[c]
    while par.get(s[-1]) and par[s[-1]] in vt and par[s[-1]] not in s: s.append(par[s[-1]])
    return s
U={}
def f(x):
    U.setdefault(x,x)
    while U[x]!=x: U[x]=U[U[x]]; x=U[x]
    return x
own=collections.defaultdict(list)
for c,s in vt.items():
    for o,h in s.items():
        if view.D.get(h,{}).get('size',0)>16: own[(o,h)].append(c)       # small bodies are folded or shared by chance
        for p in anc(c)[1:2]:
            if o in vt[p]: U[f((c,o))]=f((p,o))
for (o,h),cs in own.items():
    for c in cs[1:]: U[f((c,o))]=f((cs[0],o))
g=collections.defaultdict(set)
for c,s in vt.items():
    for o,h in s.items(): g[f((c,o))].add((c,h))
ok=set()
for l in open(H+'/decisions.tsv',encoding='utf-8'):
    r=l.rstrip('\n').split('\t')
    if r[0]=='slotname': ok.add((r[1],r[2],r[3]))
new=lambda c:C.get(c,c); rows=[]; bad=0
for k,v in sorted(g.items(),key=lambda x:(x[0][1],x[0][0])):
    o=k[1]; cnt=collections.Counter(); hs={h for _,h in v}
    for c,h in v:
        if h in N and N[h][2] not in('-',) and not N[h][2].startswith('~'): cnt[N[h][2]]+=3 if not par.get(c) or par[c] not in vt else 1
    if not cnt: continue
    w=cnt.most_common(1)[0][0]; ot={n:sorted(h for h in hs if h in N and N[h][2]==n) for n in cnt if n!=w}
    if ot: bad+=1; print(o,w,cnt[w],'<-',{n:(cnt[n],x[:3]) for n,x in ot.items()},'e.g.',sorted({new(c) for c,_ in v})[:3])
    for h in hs:
        for (so,a,b) in ok:
            if so==o and h in N and N[h][2]==a and (a!='Update' or w=='Run'): rows.append((h,b,a))
print(len(g),'slots of families,',bad,'with different names,',len(rows),'functions would change')
if '--write' in sys.argv: open(H+'/slots.tsv','w').write(''.join('\t'.join(r)+'\n' for r in sorted(set(rows))))
