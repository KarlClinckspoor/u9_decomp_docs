"""mkdb.py: naming/db.json, one record per game function: size, class, our source body, callers, callees, texts, globals, vtable slots.
Everything is read from the original program, the manifest, candidate.map and match/src; Ghidra only through the index names."""
import os,re,sys,json,struct,collections,glob
H=os.path.dirname(os.path.abspath(__file__)); U=os.path.dirname(H); sys.path.insert(0,U+'/match')
import mcheck,capstone
secs=mcheck.sections(mcheck.ORIG); END=0x710000
S={x[0]:x for x in secs}
def blob(n): _,*r=S[n]; return S[n]
IX={}
for l in open(U+'/index/functions.tsv',encoding='utf-8',newline=''):
    r=l.rstrip('\n').split('\t')
    if re.match(r'[0-9A-F]{8}$',r[0]) and len(r)>6 and r[2].isdigit(): IX[int(r[0],16)]=dict(size=int(r[2]),name=r[3],cls=r[4],grp=r[6])
F={a:e for a,e in IX.items() if e['grp'] not in('eh','fragment','filler','deaddata','library') and a<0x7108E0}
sym=collections.defaultdict(list)
for l in open(U+'/match/manifest.tsv',encoding='utf-8'):
    r=l.rstrip('\n').split('\t')
    if len(r)>4 and r[0]=='func': sym[int(r[2],16)].append(r[4])
obj={}
for l in open(U+'/match/candidate.map',errors='replace'):
    m=re.match(r'\s*[0-9a-f]{4}:[0-9a-f]{8}\s+(\S+)\s+[0-9a-f]{8}\s+(?:f\s+)?(?:i\s+)?(\S+)\.obj',l)
    if m: obj[m[1]]=m[2]
src={}
def text(o):
    if o not in src:
        p=U+'/match/src/'+o+'.cpp'; src[o]=open(p,errors='replace').read() if os.path.exists(p) else ''
        src[o]=re.sub(r'(?:typedef int \w+;\s*){6,}','/* padding */ ',src[o])
    return src[o]
hdr=collections.OrderedDict()
def header(n):
    if n not in hdr:
        p=U+'/match/include/'+n; hdr[n]=open(p,errors='replace').read() if os.path.exists(p) else ''
    return hdr[n]
def braces(t,i):
    j=t.find('{',i); k=t.find(';',i)
    if j<0 or (0<=k<j and ':' not in t[i:j]): return None
    d=0
    for p in range(j,len(t)):
        if t[p]=='{': d+=1
        elif t[p]=='}':
            d-=1
            if not d: break
    a=t.rfind('\n',0,i)+1; return t[a:p+1]
def body(s,o):
    t=text(o); m=re.match(r'\?\?([01])(\w+)@',s)
    if m: pats=[r'\b%s::%s%s\s*\('%(m[2],'~' if m[1]=='1' else '',m[2]),r'(?<![\w:])%s%s\s*\('%('~' if m[1]=='1' else '',m[2])]
    else:
        m=re.match(r'\?(\w+)@(\w+)@@',s)
        if m: pats=[r'\b%s::%s\s*\('%(m[2],m[1]),r'\b%s\s*\('%m[1]]
        else:
            m=re.match(r'[?_@]*(\w+?)(?:@@.*|@\d+)?$',s)
            if not m: return None
            pats=[r'\b%s\s*\('%m[1]]
    T=[t]+[header(h) for h in re.findall(r'#include "([^"]+)"',t)]
    for p in pats:
        for x in T:
            for q in re.finditer(p,x):
                b=braces(x,q.start())
                if b: return b
    return None
starts=set(IX); out={}; md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); callers=collections.defaultdict(set)
lo=0x740000
def cstr(v):
    try: b=mcheck.read_bytes(mcheck.ORIG,secs,v,120)
    except Exception: return None
    if not b: return None
    b=b.split(b'\0')[0]
    return b.decode('latin1') if len(b)>3 and all(32<=c<127 or c in(9,10,13) for c in b) else None
vt=collections.defaultdict(list)
for l in open(U+'/index/classes.tsv',encoding='utf-8'):
    r=l.rstrip('\n').split('\t')
    if len(r)>8:
        for x in r[8].split(';'):
            m=re.match(r'([0-9A-F]+):([0-9A-F]{8}):',x)
            if m: vt[int(m[2],16)].append(r[0]+'+'+m[1])
for va,e in F.items():
    b=mcheck.read_bytes(mcheck.ORIG,secs,va,e['size']); C=set(); G=collections.Counter(); T=[]
    for a,n,mn,op in md.disasm_lite(b,va):
        for h in re.findall(r'0x([0-9a-f]{6})\b',op):
            v=int(h,16)
            if v in starts and (mn[0]=='j' or mn in('call','push','mov')) and v!=va: C.add(v); callers[v].add(va)
            elif 0x740000<=v<0x1000000:
                s=cstr(v) if v<0x850000 else None
                if s and mn in('push','mov'): T.append(s)
                else: G['%06X'%v]+=1
    ss=[s for s in sym.get(va,[]) if s in obj]; bd=None; o=''
    for s in ss:
        bd=body(s,obj[s]); o=obj[s]
        if bd: break
    out['%06X'%va]=dict(e,sym=(ss or sym.get(va) or [''])[0],obj=o,body=bd,callees=sorted('%06X'%c for c in C),globals=[g for g,_ in G.most_common(14)],texts=T[:14],slots=vt.get(va,[])[:8],nslots=len(vt.get(va,[])))
for k,r in out.items(): r['callers']=sorted('%06X'%c for c in callers.get(int(k,16),()))
json.dump(out,open(H+'/db.json','w'))
n=len(out); b=[r for r in out.values() if r['body']]; print(n,'functions,',len(b),'with a source body,',sum(len(r['body']) for r in b)//1000,'KB of source; without:',collections.Counter(r['grp'] for r in out.values() if not r['body']))
