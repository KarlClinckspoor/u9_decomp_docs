"""apply.py TREE [LANE ..] [--dry]: put the proposed names into a copy of match/ (TREE). Never run it on match/ itself: test the build in the copy first.
1. classes: Class_00xxxxxx -> new name (all files, manifest)      2. identifiers that belong to ONE address: renamed everywhere
3. a comment above each definition: name, what it does            identifiers shared by several addresses (vf004 ..) only get the comment here
Collisions (name exists already, or two addresses would get the same symbol): the address is added, Name_5A15C0."""
import os,re,sys,json,glob,collections
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H); import view
def load(lanes=None,slots=True):
    N={}; C={}
    for f in sorted(glob.glob(H+'/proposed/*.tsv')):
        if lanes and os.path.basename(f)[:-4] not in lanes: continue
        for l in open(f,encoding='utf-8'):
            r=l.rstrip('\n').split('\t')
            if re.match(r'[0-9A-F]{6}$',r[0]) and len(r)==6: N[r[0]]=r
    for f in sorted(glob.glob(H+'/fields/*.tsv')):
        if lanes and os.path.basename(f)[:-4] not in lanes: continue
        for l in open(f,encoding='utf-8'):
            r=l.rstrip('\n').split('\t')
            if len(r)>=3 and re.match(r'Class_00[0-9A-F]{6}$',r[0]) and r[1]=='-' and re.match(r'[A-Z]\w+$',r[2]): C.setdefault(r[0],r[2])
    if os.path.exists(H+'/decisions.tsv'):
        for l in open(H+'/decisions.tsv',encoding='utf-8'):
            r=l.rstrip('\n').split('\t')
            if r[0] in N and len(r)>2: N[r[0]][2]=r[2]; N[r[0]][1]=r[1] if r[1]!='-' else N[r[0]][1]
            elif r[0].startswith('Class_') and len(r)>2: C[r[0]]=r[2]
    if slots and os.path.exists(H+'/slots.tsv'):
        for l in open(H+'/slots.tsv'):
            h,b,a=l.rstrip('\n').split('\t')
            if h in N and N[h][2]==a: N[h][2]=b
    return N,C
def ident(s):
    m=re.match(r'\?\?([01])(\w+)@@',s)
    if m: return ('ctor' if m[1]=='0' else 'dtor',m[2])
    m=re.match(r'\?(\w+)@(?:(\w+)@)?(?:\w+@)*@',s)
    if m: return ('meth' if m[2] else 'free',m[1])
    m=re.match(r'[_@]?([A-Za-z]\w*?)(?:@\d+)?$',s)
    return ('c',m[1]) if m else ('?',s)
def main(tree,lanes,dry,force=frozenset(),apart=frozenset()):
    N,C=load(lanes); files=sorted(glob.glob(tree+'/src/*.cpp')+glob.glob(tree+'/src/*.inc')+glob.glob(tree+'/src/*.h')+glob.glob(tree+'/include/**/*.h',recursive=True)+glob.glob(tree+'/include/**/*.inc',recursive=True)); T={f:open(f,encoding='latin1',newline='').read() for f in files}
    man=[l.rstrip('\n').split('\t') for l in open(tree+'/manifest.tsv',encoding='latin1')]
    mk={int(r[2],16) and ident(r[4])[1] for r in man if len(r)>4 and r[0] in('func','stub')}
    ft={f:set(re.findall(r'[A-Za-z_]\w*',re.sub(r'//[^\n]*|/\*.*?\*/','',t,flags=re.S))) for f,t in T.items()}; toks=set().union(*ft.values()); where=collections.defaultdict(set)
    inc={f:re.findall(r'#include\s+"([^"]+)"',t) for f,t in T.items()}
    def closure(f,seen):
        for i in inc.get(f,()):
            for q in (os.path.join(os.path.dirname(f),i),tree+'/include/'+i,tree+'/src/'+i):
                q=os.path.normpath(q)
                if q in T and q not in seen: seen.add(q); closure(q,seen)
        return seen
    for f in T:
        if f.endswith('.cpp'):
            for g in closure(f,{f}):
                for w in ft[g]&mk: where[w].add(f)
    given=collections.defaultdict(list)
    var=set()                                        # names that also stand for a variable or a member somewhere
    for t in T.values():
        u=re.sub(r'//[^\n]*|/\*.*?\*/','',t,flags=re.S); var|=set(re.findall(r'(?<!\w)([A-Za-z_]\w*)(?!\w)(?!\s*\()',u))|set(re.findall(r'[:,]\s*([a-z]\w*)\([^()]*\)\s*(?=[,{])',u))
    # which struct declares which identifier; free functions: 'free' (they clash wherever they meet)
    home=collections.defaultdict(set)
    for f,t in T.items():
        for m in re.finditer(r'\b(?:struct|class)\s+(\w+)[^;{}()]*\{',t):
            d=1; p=m.end()
            while d and p<len(t): d+=(t[p]=='{')-(t[p]=='}'); p+=1
            for w in set(re.findall(r'[A-Za-z_]\w*',re.sub(r'\{[^{}]*\}','',t[m.end():p])))&mk: home[w].add(m[1])
    for r in man:
        if len(r)>4 and r[0] in('func','stub'):
            k,i=ident(r[4])
            if k in('free','c'): home[i].add('free')
            elif k=='meth': home[i].add(re.match(r'\?\w+@(\w+)@',r[4])[1])
    up=collections.defaultdict(set)                  # base classes: a name in a derived class hides the same name of its base
    for t in T.values():
        for m in re.finditer(r'\b(?:struct|class)\s+(\w+)\s*:\s*([^{};()]+)\{',t): up[m[1]]|=set(re.findall(r'\w+',m[2]))-{'public','private','protected','virtual'}
    def line(c,seen=None):
        seen=set() if seen is None else seen
        for b in up.get(c,()):
            if b not in seen: seen.add(b); line(b,seen)
        return seen
    anc={c:line(c) for c in list(up)}
    def related(i,j):
        if home[i]&home[j]: return True
        return any(b in anc.get(a,()) or a in anc.get(b,()) for a in home[i] for b in home[j] if a!='free' and b!='free')
    api=set(re.findall(r'extern "C"[^;{]*?(\w+)\s*\(','\n'.join(T.values()))); toks|=api; toks|={'WinMain','main','DllMain','Sleep','PlaySound','CreateFont','DrawText','GetObject','LoadImage','LoadString','SetPort','min','max'}
    idv=collections.defaultdict(set)
    for r in man:
        if len(r)>4 and r[0] in('func','stub'): k,i=ident(r[4]); idv[i].add('%06X'%int(r[2],16)) if k in('meth','free','c') else None
    R={}; used={}; log=collections.Counter()
    for c,n in sorted(C.items()):
        if n in toks or n in used: n=n+'_'+c[-6:]; log['class with address']+=1
        used[n]=c; R[c]=n
    for i,v in sorted(idv.items(),key=lambda x:(x[0] in apart,x[0])):
        if len(v)!=1: log['shared identifier']+=any(x in N for x in v); continue
        h=next(iter(v))
        if not re.search(r'[0-9A-Fa-f]{5,6}',i) and (len(i)<3 or i in var): log['also a variable']+=1; continue
        if i in api or h not in N or N[h][2]=='-' or not re.match(r'[A-Z]\w*$',N[h][2]) or i.startswith(('operator','_')) : continue
        n=N[h][2]
        if n==N[h][1]: continue
        if i==n or re.sub(r'_(00)?[0-9A-Fa-f]{6}$','',i)==n and n in toks: log['named so already']+=1; continue
        if n in toks or i in force: n=n+'_'+h; log['function with address']+=1
        k=0
        if i in apart: n=re.sub(r'_[0-9A-F]{6}$','',n)+'_'+h; k=1; log['stand-in with address']+=1
        while n in toks or i in apart and given[n] or any(where[i]&where[j] and related(i,j) for j in given[n]):       # one function, two of our identifiers in one file: keep them apart
            k+=1; n=re.sub(r'(_[0-9A-F]{6})?(_\d)?$','',n)+'_'+h+('_%d'%k if k>1 else ''); log['second identifier']+=1
        given[n].append(i)
        used[n]=h; R[i]=n; log['function']+=1
    pat=re.compile(r'(?<![\w"])[A-Za-z_]\w*'); suf=re.compile(r'(\w*_)?(Class_00[0-9A-F]{6})(_\w+|[a-z])?$')
    HEX=re.compile(r'[0-9A-Fa-f]{5,6}'); m0=lambda w:re.match(r'\w+',w)
    def sub(m):
        w=m[0]
        if w in R: return R[w]
        q=suf.match(w); return (q[1] or '')+R[q[2]]+(q[3] or '') if q and q[2] in R else w
    obj={r['sym']:h for h,r in view.D.items() if r['sym']}; seen=set()
    com=collections.defaultdict(list)
    for h,r in N.items():
        d=view.D[h]
        if d['obj'] and d['body'] and len(r[3])>7: com[d['obj']].append((d['body'],h,r))
    nc=0; out={}
    for f,t in T.items():
        o=os.path.basename(f)[:-4]; inc='\r\n' if '\r\n' in t[:3000] else '\n'
        for b,h,r in com.get(o,()):
            fl=b.split('\n')[0]
            if len(fl)<12 or t.count(fl)!=1 or fl[0] in ' \t#' : continue
            cl=C.get(r[1],r[1]); nm=(cl+'::' if cl!='-' else '')+r[2] if r[2]!='-' else 'not named'; i=t.index(fl)
            if i and t[i-1]!='\n' or t[max(0,i-3):i].rstrip('\r\n').endswith('\\'): continue
            t=t[:i]+('// %s %s: %s'%(h,nm,r[3].encode('ascii','replace').decode())).rstrip('\\ ')+inc+t[i:]; nc+=1
        # identifiers without an address in them are also used for variables: only where a call or declaration follows, never one or two letters
        def code(m):
            if m[2] or m[1]: return m[0] if m[2] or re.match(r'// [0-9A-F]{6} ',m[1]) else pat.sub(lambda q:sub(q) if HEX.search(q[0]) else q[0],m[1])
            w=m[3]
            return sub(m0(w)) if HEX.search(w) or (len(w)>2 and w in R and re.match(r'\s*\(',m.string[m.end():m.end()+8])) else w
        out[f]=re.sub(r'(//[^\n]*)|("(?:\\.|[^"\\\n])*")|((?<!\w)[A-Za-z_]\w*)',code,t)
    ch=[f for f in T if out[f]!=T[f]]; mc=0
    def msub(s):
        if s.startswith('static:') and '@?' in s: return re.sub(r'Class_00[0-9A-F]{6}',lambda m:R.get(m[0],m[0]),re.sub(r'(?<=\?)([A-Za-z]\w*)(?=@)',lambda m:R.get(m[0],m[0]),s))
        k,i=ident(s)
        if k in('meth','free','c') and i in R: s=s.replace(i,R[i],1)
        return re.sub(r'Class_00[0-9A-F]{6}',lambda m:R.get(m[0],m[0]),s)
    # two identifiers of ours that would become one linker symbol: the real definition (func row) keeps the name, the stand-ins get the address
    grp=collections.defaultdict(dict)
    for r in man:
        if len(r)>4 and r[0] in('func','stub'): s=r[4].strip(); g=grp[msub(s)]; g[s]=min(g.get(s,1),r[0]!='func')
    A=set()
    for g in grp.values():
        if len(g)>1:
            best=min(g,key=lambda s:(g[s],s)); A|={ident(s)[1] for s in g if s!=best and ident(s)[1]!=ident(best)[1]}
    A&=set(R)
    if A-apart: return main(tree,lanes,dry,force,apart|A)
    for r in man:
        if len(r)>4 and r[0][0]!='#': s=msub(r[4]); mc+=s!=r[4]; r[4]=s
    by=collections.defaultdict(set); [by[r[4]].add(r[2]) for r in man if len(r)>4 and r[0] in('func','stub')]; dup=[(s,v) for s,v in by.items() if len(v)>1]
    if dup and len(force)<4000:                       # two addresses, one symbol: those identifiers keep the address
        F={i for i in R if R[i] in {ident(s)[1] for s,_ in dup}}
        if F-force: return main(tree,lanes,dry,force|F,apart)
    print(dict(log),'files changed',len(ch),'comments',nc,'manifest symbols',mc,'symbols with two addresses',len(dup),dup[:3])
    if not dry:
        for f in ch: open(f,'w',encoding='latin1',newline='').write(out[f])
        open(tree+'/manifest.tsv','w',encoding='latin1').write('\n'.join('\t'.join(r) for r in man)+'\n'); json.dump(R,open(H+'/applied.json','w'),indent=0)
if __name__=='__main__':
    a=[x for x in sys.argv[1:] if x[:2]!='--']; t=os.path.abspath(a[0]); assert os.path.basename(t)!='match','only in a copy'; main(t,a[1:],'--dry' in sys.argv,apart=frozenset(open(H+'/apart.txt').read().split()))
