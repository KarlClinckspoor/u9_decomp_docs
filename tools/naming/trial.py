"""trial.py TREE [--jobs 3]: compile every file of a match/ copy that changed, list ALL failures (build.py stops at the first), fill its build cache."""
import sys,os,json,glob,hashlib,re,concurrent.futures as cf
T=os.path.abspath(sys.argv[1]); sys.path.insert(0,T); os.chdir(T); import vc5
J=int(sys.argv[sys.argv.index('--jobs')+1]) if '--jobs' in sys.argv else 3
assert vc5.ROOT==T,(vc5.ROOT,T); cp=T+'/obj/.buildcache.json'; cache=json.load(open(cp)) if os.path.exists(cp) else {}
def key(s): r=os.path.relpath(s,T); return hashlib.sha1(open(s,'rb').read()+b'\0'+' '.join(vc5.flags_for(r)).encode()+b'\0'+vc5.dep_sha1(s).encode()).hexdigest()
W=[]
for s in sorted(glob.glob(T+'/src/*.cpp')):
    r=os.path.relpath(s,T); o='obj/'+os.path.basename(s)[:-4]+'.obj'; k=key(s)
    if cache.get(r)!=k or not os.path.exists(o): W.append((r,o,k))
print(len(W),'to compile',flush=True); bad=[]; ERR=[]
def one(w):
    p=vc5.compile_one(w[0],w[1]); return w,p.returncode,p.stdout
with cf.ThreadPoolExecutor(J) as ex:
    for n,(w,rc,out) in enumerate(ex.map(one,W)):
        if rc:
            ERR+=[(m[1],int(m[2]),m[3]) for m in re.finditer(r'^([^\n(]+)\((\d+)\) : (?:fatal )?error (C\d+: [^\n]*)',out.replace('\r',''),re.M)]
            cache.pop(w[0],None); bad.append(w[0]); print('FAIL',w[0],' | '.join(re.findall(r'error [^\n]*',out)[:2]),flush=True)
        else: cache[w[0]]=w[2]
        if n%200==199: json.dump(cache,open(cp,'w'))
json.dump(cache,open(cp,'w')); json.dump(ERR,open(T+'/virt_errors.json','w')); print(len(bad),'failed of',len(W))
