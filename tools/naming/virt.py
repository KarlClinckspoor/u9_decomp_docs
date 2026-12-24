"""virt.py TREE [--round]: second step, after apply.py: identifiers shared by several addresses (vf004, init, load ..) become the real names, class by class.
First call: rename declarations and Class::definitions of every struct whose (struct, identifier) has one named address in the manifest; bases and derived structs that declare it too go along.
--round: read the compile errors in TREE/virt_errors.json (trial.py --errors) and rename the call sites the compiler complains about. A file that can't be repaired is reported; revert.py takes its structs back."""
import os,re,sys,json,collections,glob
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H); import apply
T=os.path.abspath(sys.argv[1]); assert os.path.basename(T)!='match'
N,C=apply.load(); MAP=T+'/virt_map.json'
rd=lambda f:open(f,encoding='latin1',newline='').read()
def wr(f,t): open(f,'w',encoding='latin1',newline='').write(t)
files=sorted(glob.glob(T+'/src/*.cpp')+glob.glob(T+'/src/*.inc')+glob.glob(T+'/include/**/*.h',recursive=True)+glob.glob(T+'/include/**/*.inc',recursive=True))
SR=re.compile(r'\b(?:struct|class)\s+(\w+)\s*(:[^;{}()]*)?\{')
def structs(t):
    for m in SR.finditer(t):
        d=1; p=m.end()
        while d and p<len(t): d+=(t[p]=='{')-(t[p]=='}'); p+=1
        yield m[1],re.findall(r'\w+',re.sub(r'\b(public|virtual|private|protected)\b','',m[2] or '')),m.end(),p
def first():
    man=[l.split('\t') for l in rd(T+'/manifest.tsv').split('\n')]; idv=collections.defaultdict(set); rows=[]
    for r in man:
        if len(r)>4 and r[0] in('func','stub'):
            m=re.match(r'\?(\w+)@(\w+)@@',r[4].strip())
            if m: h='%06X'%int(r[2],16); idv[m[1]].add(h); rows.append((m[2],m[1],h))
    want=collections.defaultdict(set)
    for c,i,h in rows:
        if len(idv[i])>1 and re.match(r'(vf[0-9A-F]{3}|v\d+|s[0-9a-f]+|[a-z]\w*)$',i): want[(c,i)].add(N[h][2] if h in N and N[h][2]!='-' and re.match(r'[A-Z]\w*$',N[h][2]) else None)
    want={k:next(iter(v)) for k,v in want.items() if len(v)==1 and None not in v}
    # families: a struct and its bases, when both declare the identifier
    base=collections.defaultdict(set); decl=collections.defaultdict(set); X={f:rd(f) for f in files}
    for f,t in X.items():
        for c,b,a,z in structs(t):
            base[c]|=set(b); decl[c]|=set(re.findall(r'\b(\w+)\s*\(',re.sub(r'\{[^{}]*\}','',t[a:z])))
    ch=collections.defaultdict(set)
    for c,b in base.items():
        for x in b: ch[x].add(c)
    def fam(c,i):
        S={c}; q=[c]
        while q:
            x=q.pop()
            for y in base.get(x,set())|ch.get(x,set()):
                if y not in S: S.add(y); q.append(y)
        return {x for x in S if i in decl.get(x,())}|{c}
    M={}; bad=set()
    for (c,i),n in sorted(want.items()):
        F=fam(c,i); ns={want[(x,i)] for x in F if (x,i) in want}
        if len(ns)>1 or any(n in decl.get(x,()) for x in F): bad|={(x,i) for x in F}; continue
        for x in F: M[(x,i)]=n
    for k in bad: M.pop(k,None)
    SK=H+'/virt_skip.txt'                          # class and new name that can't stand (clash, override of another form): this family keeps the old identifier
    for l in (open(SK) if os.path.exists(SK) else ()):
        x,n=l.split()[:2]
        for (c,i) in [k for k,v in M.items() if k[0]==x and v==n]:
            for y in fam(c,i): M.pop((y,i),None); bad.add((y,i))
    by=collections.defaultdict(dict)
    for (c,i),n in M.items(): by[c][i]=n
    nf=0
    def look(c,i,seen=()):                       # the name of i seen from inside class c: own declaration first, then the bases
        if i in by.get(c,{}): return by[c][i]
        if i in decl.get(c,()): return None
        for b in sorted(base.get(c,())):
            if b not in seen:
                n=look(b,i,(*seen,c))
                if n: return n
    ids={i for c,i in M}
    CALL=re.compile(r'(?<![\w.>:~"])([A-Za-z_]\w*)(?=\s*\()'); THIS=re.compile(r'(\bthis\s*->\s*)(\w+)(?=\s*\()')
    def inside(c,body):
        body=THIS.sub(lambda m:m[1]+(m[2] in ids and look(c,m[2]) or m[2]),body)
        return CALL.sub(lambda m:m[1] in ids and look(c,m[1]) or m[1],body)
    DEF=re.compile(r'^(?![\s/#}])[^\n;={}]*?\b(\w+)::(?:~?\w+|operator[^(\n]+)\s*\([^;{}]*\{',re.M)
    def end(t,p):
        d=1
        while d and p<len(t): d+=(t[p]=='{')-(t[p]=='}'); p+=1
        return p
    for f,t in X.items():
        o=t; E=[]
        for c,b,a,z in structs(t): E.append((a,z,by.get(c,{}),c))
        for a,z,m,c in sorted(E,reverse=True):
            seg=t[a:z]; depth=0; out=[]; last=0
            for q in re.finditer(r'[{}]|\b\w+\b',seg):
                w=q[0]
                if w=='{': depth+=1
                elif w=='}': depth-=1
                elif depth==0 and w in m and re.match(r'\s*\(',seg[q.end():]): out.append(seg[last:q.start()]); out.append(m[w]); last=q.end()
            seg=''.join(out)+seg[last:]; out=[]; depth=0; last=0
            for q in re.finditer(r'[{}]',seg):   # bodies of inline functions
                if q[0]=='{':
                    if depth==0: out.append(seg[last:q.start()]); last=q.start()
                    depth+=1
                else:
                    depth-=1
                    if depth==0: out.append(inside(c,seg[last:q.end()])); last=q.end()
            t=t[:a]+''.join(out)+seg[last:]+t[z:]
        t=re.sub(r'\b(\w+)::(\w+)(?=\s*\()',lambda m:m[1]+'::'+by[m[1]][m[2]] if m[1] in by and m[2] in by[m[1]] else m[0],t)
        out=[]; last=0
        for m in DEF.finditer(t):
            if m.start()<last: continue
            z=end(t,m.end()); out.append(t[last:m.end()]); out.append(inside(m[1],t[m.end():z])); last=z
        t=''.join(out)+t[last:]
        if t!=o: wr(f,t); nf+=1
    for r in man:
        if len(r)>4:
            m=re.match(r'\?(\w+)@(\w+)@@',r[4])
            if m and (m[2],m[1]) in M: r[4]='?'+M[(m[2],m[1])]+r[4][1+len(m[1]):]
    wr(T+'/manifest.tsv','\n'.join('\t'.join(r) for r in man)); json.dump([[c,i,n] for (c,i),n in M.items()],open(MAP,'w'))
    print(len(want),'wanted,',len(M),'(struct, identifier) renamed,',len(bad),'left because of clashes,',nf,'files')
def again():
    M={(c,i):n for c,i,n in json.load(open(MAP))}; E=json.load(open(T+'/virt_errors.json')); B=collections.defaultdict(set)
    for f in files:
        for c,b,_,_ in structs(rd(f)): B[c]|=set(b)
    def get(c,i,seen=()):                 # the class itself, then its bases
        if (c,i) in M: return M[(c,i)]
        for b in sorted(B.get(c,())):
            if b not in seen:
                n=get(b,i,(*seen,c))
                if n: return n
    done=0; left=collections.Counter(); ed=collections.defaultdict(set)
    for f,ln,msg in E:
        p=os.path.normpath(T+'/'+f.replace('\\','/')); m=re.search(r"'(\w+)' : is not a member of '(\w+)'",msg)
        if m and get(m[2],m[1]): ed[(p,ln)].add((m[1],get(m[2],m[1]),'mem')); continue
        m=re.search(r"'(\w+)' : undeclared identifier",msg)
        if m: ed[(p,ln)].add((m[1],None,'free')); continue
        left[msg[:70]]+=1
    for (p,ln),s in ed.items():
        L=rd(p).split('\n'); x=L[ln-1]
        for i,n,k in s:
            if k=='free':          # inside a method: class of the nearest definition above
                n=None
                for j in range(ln-1,-1,-1):
                    m=re.match(r'[^\s/#}].*?\b(\w+)::(?:~?\w+|operator[^(]+)\s*\(',L[j])
                    if m: n=get(m[1],i); break
                if not n: left['undeclared '+i]+=1; continue
                y=re.sub(r'(?<![\w.>:])%s(?=\s*\()'%i,n,x)
            else: y=re.sub(r'((?:->|\.|::)\s*)%s(?=\s*\()'%i,lambda m:m[1]+n,x)
            if y==x:                       # inside a macro used on this line: repair the #define
                used=set(re.findall(r'\w+',L[ln-1])); go=True
                while go:                  # macros that use macros
                    go=False
                    for j,z in enumerate(L):
                        d=re.match(r'\s*#\s*define\s+(\w+)',z)
                        if d and d[1] in used:
                            e=j
                            while L[e].rstrip().endswith('\\'): e+=1
                            b='\n'.join(L[j:e+1]); w=set(re.findall(r'\w+',b))-used
                            if w: used|=w; go=True
                            q=re.sub(r'(?<![\w])%s(?=\s*\()'%i,n,b) if k=='free' else re.sub(r'((?:->|\.|::)\s*)%s(?=\s*\()'%i,lambda m:m[1]+n,b)
                            if q!=b: L[j:e+1]=q.split('\n'); done+=1
            done+=y!=x; x=y
        L[ln-1]=x; wr(p,'\n'.join(L))
    print(done,'call sites changed; not handled:',left.most_common(12))
def skip():
    E=json.load(open(T+'/virt_errors.json')); SK=H+'/virt_skip.txt'; S=set(open(SK).read().split('\n')) if os.path.exists(SK) else set(); n0=len(S); K=[json.loads(json.dumps(x)) for x in json.load(open(MAP))]
    for f,ln,m in E:
        if not re.match(r'C(2535|2555|2556|2084|2082|2371|2264|2511)\b',m): continue
        for c,n in re.findall(r'(\w+)::(\w+)\(?',m): S.add(c+' '+n)
        for n in re.findall(r"C2556: '(\w+)'",m):
            for c,i,x in K:
                if x==n and re.search(r'\b%s\b'%c,rd(os.path.normpath(T+'/'+f.replace('\\','/')))): S.add(c+' '+n)
    S.discard(''); open(SK,'w').write('\n'.join(sorted(S))+'\n'); print(len(S)-n0,'new entries in virt_skip.txt')
again() if '--round' in sys.argv else skip() if '--skip' in sys.argv else first()
