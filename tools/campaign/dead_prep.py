"""dead_prep.py BATCH N [--list] [--bytes B] [--maxn M]: worker tasks for the unused code (maintainer yes 2026-12-23), from index + dead/functions.tsv.
A class (both matched neighbours are its methods) never goes to two workers; everything else stays with its address neighbours.
Skips what already passes, what an earlier D prompt gave out, and the two hand-written ranges 519850 51B7F0. Snapshot must be fresh (make_snapshot.sh)."""
import csv,sys,os,re,glob,json,collections,subprocess
ME=os.path.dirname(os.path.abspath(__file__)); U=ME+'/..'; sys.path.insert(0,U+'/match'); sys.path.insert(0,ME)
import progress as Pg,oaflags
arg=lambda k,d: int(sys.argv[sys.argv.index(k)+1]) if k in sys.argv else d
B,N=sys.argv[1],int(sys.argv[2]); LIM,MAXN=arg('--bytes',6500),arg('--maxn',60)
ps=set(json.load(open(U+'/match/results.json'))['pass_list']); rows=Pg.load_manifest(); done={r['va'] for r in rows if r['kind']=='func' and r['name'] in ps}
given=set()
for f in glob.glob(ME+'/prompt_D*_sonnet.md'): given|={int(x,16) for x in re.findall(r'^\| 0x00([0-9A-F]{6}) \|',open(f).read(),re.M)}
src={}      # function -> matched source file
sym={r['va']:r['symbol'] if 'symbol' in r else r.get('sym','') for r in rows if r['kind']=='func'}
for f in glob.glob(U+'/match/src/*.cpp'):
    b=os.path.basename(f)
    if 'stubs' in b: continue
    for x in re.findall(r'(?<![0-9A-Fa-f])(?:0x)?(?:00)?([4-7][0-9A-Fa-f]{5})(?![0-9A-Fa-f])',b+' '+open(f,errors='replace').read()): src.setdefault(int(x,16),b)
gen=lambda c: c in('','-','?') or re.match(r'(Area|Region|Anon)_',c)
F=[r for r in csv.DictReader(open(ME+'/dead/functions.tsv'),delimiter='\t') if r['kind'] in('code','unsure')]
F=[r for r in F if int(r['va'],16) not in done|given and int(r['size'])>0]
G=collections.OrderedDict()
for r in F:
    k=r['class_before'] if r['class_before']==r['class_after'] and not gen(r['class_before']) else None
    G.setdefault(('C',k) if k else ('R',int(r['va'],16)>>12),[]).append(r)
P=[]; cur=[]
sz=lambda g: sum(int(r['size']) for r in g)
for k,g in sorted(G.items(),key=lambda x:x[1][0]['va']):
    if cur and (sz(cur)+sz(g)>LIM or len(cur)+len(g)>MAXN): P.append(cur); cur=[]
    cur=cur+g
if cur: P.append(cur)
print(len(F),'functions',sz(F),'B in',len(P),'tasks')
if '--list' in sys.argv:
    for p in P: print(p[0]['va'],p[-1]['va'],len(p),sz(p),max(int(r['size']) for r in p))
    sys.exit()
T=open(ME+'/prompt_dead.md').read(); out=[]
for i,p in enumerate(P[:N]):
    rid=B+'abcdefghijklmnop'[i]; run=f'{U}/match_eval_{rid}_sonnet'; bud=len(p)//2+12; p.sort(key=lambda r:r['va']); t=[]
    for r in p:
        a=int(r['va'],16); b,n=int(r['before'],16),int(r['after'],16); h=oaflags.hint(a)
        t.append(f"| 0x{a:08X} | {r['size']} | {r['class_before'] or 'free'} {b:X} `{src.get(b,'-')}` | {r['class_after'] or 'free'} {n:X} `{src.get(n,'-')}` | {'same shape as '+r['twins'] if r['twins'] else ''}{' /Oa' if h=='use' else ''} |")
    s=T
    for k,v in (('{RID}',rid),('{N}',str(len(p))),('{B}',str(sz(p))),('{BUDGET}',str(bud)),('{TABLE}','\n'.join(t)),('{RUNDIR}',os.path.abspath(run))): s=s.replace(k,v)
    open(f'{ME}/prompt_{rid}_sonnet.md','w').write(s); print(subprocess.run(['bash',ME+'/make_run.sh',rid+'_sonnet'],capture_output=True,text=True).stdout.strip()[-30:],len(p),sz(p))
    os.makedirs(run+'/scratch',exist_ok=True); open(run+'/BUDGET','w').write(f'{bud}\n'); out.append(f'{rid}\tPk_{rid}\n')
open(f'{ME}/cycle_{B}.tsv','w').write(''.join(out))
