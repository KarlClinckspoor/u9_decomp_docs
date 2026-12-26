"""U9_VER=107 versweep.py SRC MARK OLDADDR[:SYMPART:SIZE],... LO HI [STEP]   insert N typedefs before the line that contains MARK (or 'TOP'); report byte differences per function"""
import sys,os,re,struct
sys.path.insert(0,'tools')
os.environ.setdefault('U9_VER','118')
import vc5,ver
from concurrent.futures import ThreadPoolExecutor
D='build/%s/sweep_tmp'%os.environ['U9_VER']; os.makedirs(D,exist_ok=True)
src,mark,targets,lo,hi=sys.argv[1:6]; step=int(sys.argv[6]) if len(sys.argv)>6 else 1
flagsrc=os.environ.get('AS',src)
exe=open(ver.ORIG,'rb').read()
def orig(va,n):
    pe=struct.unpack_from('<I',exe,60)[0]; ns=struct.unpack_from('<H',exe,pe+6)[0]; so=pe+24+struct.unpack_from('<H',exe,pe+20)[0]
    base=struct.unpack_from('<I',exe,pe+52)[0]
    for i in range(ns):
        vs,rva,rs,ro=struct.unpack_from('<IIII',exe,so+40*i+8)
        if base+rva<=va<base+rva+vs: return exe[ro+va-base-rva:ro+va-base-rva+n]
def syms(p):
    d=open(p,'rb').read(); ns=struct.unpack_from('<H',d,2)[0]; st,nsy=struct.unpack_from('<II',d,8); str0=st+18*nsy; out={}
    i=0
    while i<nsy:
        e=d[st+18*i:st+18*i+18]
        nm=e[:8].rstrip(b'\0').decode('latin1') if e[:4]!=b'\0\0\0\0' else d[str0+struct.unpack_from('<I',e,4)[0]:].split(b'\0',1)[0].decode('latin1')
        v,sec,ty,cl,aux=struct.unpack_from('<IhHBB',e,8)
        if sec>0 and cl in(2,3) and ty==0x20:
            o=20+40*(sec-1); rs,ro,rr=struct.unpack_from('<III',d,o+16); nr=struct.unpack_from('<H',d,o+32)[0]
            b=bytearray(d[ro:ro+rs]); m=set()
            for k in range(nr):
                a=struct.unpack_from('<I',d,rr+10*k)[0]; m|=set(range(a-v,a-v+4))
            out[nm]=(bytes(b[v:]),m)
        i+=1+aux
    return out
T=[]
rows={l.split('\t')[1].upper():l.rstrip('\n').split('\t') for f in ['build/%s/fail.tsv'%os.environ['U9_VER']] if os.path.exists(f) for l in open(f) if '\t' in l}
for t in targets.split(','):
    p=t.split(':')
    if len(p)==1: r=rows[p[0].upper()]; T.append((p[0],int(r[3]),r[6]))
    else: T.append((p[0],int(p[2]),p[1]))
txt=open(src,errors='surrogateescape').read()
def run(n):
    f='%s/s%d_%d.cpp'%(D,os.getpid(),n); ob=f[:-3]+'obj'
    ins=''.join('typedef int zsw%d;\n'%i for i in range(n))
    if mark=='TOP':
        m=re.match(r'(?:\s*//[^\n]*\n)*',txt).end()
    else:
        m=txt.index(mark); m=txt.rfind('\n',0,m)+1
    open(f,'w',errors='surrogateescape').write(txt[:m]+ins+txt[m:])
    fl=vc5.BASE_FLAGS+['/DU9_VER='+ver.V]+vc5._marker_flags(src)
    q=vc5.run(['wine',vc5.CL,'/c','/nologo']+fl+['/Iinclude',f,'/Fo'+ob])
    if q.returncode: return n,q.stdout[-600:]
    s=syms(ob); r=[]
    for a,sz,sy in T:
        k=[x for x in s if x==sy] or [x for x in s if sy in x]
        if not k: r.append('?'); continue
        b,m=s[k[0]]; o=orig(int(a,16),sz)
        r.append(sum(1 for i in range(sz) if i not in m and (i>=len(b) or b[i]!=o[i])))
    os.remove(f); os.remove(ob); return n,r
vc5.ensure_wineserver()
prev=None
with ThreadPoolExecutor(3) as ex:
    for n,r in ex.map(run,range(int(lo),int(hi)+1,step)):
        if r!=prev or isinstance(r,str): print(n,r,flush=True)
        prev=r
        if isinstance(r,str): break
