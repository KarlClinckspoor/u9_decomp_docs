"""passes.py WHAT FILE.cpp [--func HEX or name part] [--raw] [-v] : one decision of the real C2 per function, as a table (about 5 s; no fixed files, writes only w/).
WHAT  merge    equal endings: every pair C2 compared, how many tuples are equal, their size, MERGED or not (they merge above 20 bytes)
      layout   order of the blocks (as source lines) after each pass that changed it; `>N` = ends with a jump to the block of line N
      slots    stack slots: frame classes in final order (last = highest address), size, weight, density = weight*1000/size, members
      split    candidates that got no register, the pieces they were cut into, and the round robin of the pieces (RR)
      numbers  candidate numbers in the order they are taken (+) and given back (-): equal priorities follow these numbers
Lines are lines of FILE.cpp counted from the function's opening brace where C2 counts so. --raw: the log itself. -v: merge: also pairs without an equal tuple and all jumps.
For registers (priorities) use ctrace.py, for instruction order sched/sched.py, for operand order predictor/predict.py -v."""
import sys,os,re,struct,subprocess
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import ctrace as t,rowpick as R
D=t.H+'/passes'; EXE=D+'/passes.exe'; w=lambda p:'Z:'+os.path.abspath(p).replace('/','\\'); SP=t.H+'/../../toolchain/msvc5-sp3'
LAY='421e3e 421e45 421e4c 421e53 421e5f 45347b 453496 4534a4 4534b4 4534c2 4534c9 4534d7 4534ea 4534f8 453506 453514 453522 453530 453537 453558 453566 453574 453582 453599 4535a7 4535b5 4535dc 4535ea 4535f8 4535ff 45360d 45362c 45363a 453648 453663 453680 453687 45369d 4536ab 4536cc 4536da 4536e8 4536f6 4536fd 453714'
BPS={'merge':'42d2aa 446590 4465d6 44665c 4363c0 436472 432f03','layout':LAY,'slots':'43f93b 440cbd 440d4f 440dfa 43fcc6 43f9f1',
     'numbers':'40ebee 40ece7 417300 41b8fb','split':'42b701 42b620 42b6ad 435e2a 435c37 416fe7 4171fd 41b8fb 417300 42a90e 435f38'}
def build():
    o=t.H+'/w/passes_%d.obj'%os.getpid(); r=t.cc(w(D+'/passes.c'),w(o),['/O1'],cl=SP+'/BIN/CL.EXE')
    if r.returncode: sys.exit(r.stdout[-900:])
    e=dict(t.vc5.ENV); e['LIB']=w(SP+'/LIB'); n=EXE+'.%d.exe'%os.getpid()
    q=subprocess.run(['wine',t.vc5.LINK,'/nologo',w(o),'/out:'+w(n),'kernel32.lib'],cwd=D,env=e,capture_output=True,text=True,stdin=subprocess.DEVNULL); os.remove(o)
    if q.returncode: sys.exit(q.stdout[-900:])
    os.replace(n,EXE)
def names(obj):
    """functions of the object in the order C2 compiled them"""
    d=open(obj,'rb').read(); so,ns=struct.unpack_from('<II',d,8); st=so+18*ns; i=0; o=[]
    while i<ns:
        raw=d[so+18*i:so+18*i+18]; _,sec,ty,cl,aux=struct.unpack_from('<IhHBB',raw,8)
        if ty==0x20 and sec>0 and cl in (2,3):
            p,=struct.unpack_from('<I',raw,4); o.append((raw[:8].rstrip(b'\0') if raw[:4]!=b'\0'*4 else d[st+p:d.index(b'\0',st+p)]).decode('latin-1'))
        i+=1+aux
    return o
def log(src,what,verbose=False):
    """[(function name, [log lines])]"""
    if not os.path.exists(EXE) or os.path.getmtime(EXE)<os.path.getmtime(D+'/passes.c'): build()
    P=t.H+'/w/ps_%d'%os.getpid(); cwd=os.getcwd()
    t.vc5.ENV['C2BPS']=','.join(sorted(set(BPS[what].split())|{'414a64'})); t.vc5.ENV['C2REAL']=w(SP+'/BIN/C2.EXE')
    if verbose: t.vc5.ENV['C2V']='1'
    inc=[x for x in ('include',t.H+'/../../include') if os.path.isdir(x)]
    try:
        r=t.cc(w(src),w(P+'.obj'),R.flags(src)+['/B2'+w(EXE)]+['/I'+w(x) for x in inc],cl=t.vc5.CL,log=w(P+'.log'),cwd=cwd)
        if r.returncode or not os.path.exists(P+'.log'): sys.exit('compile failed:\n'+(r.stdout+r.stderr)[-900:])
        return open(P+'.log',errors='replace').read().split('\n')[1:],names(P+'.obj')
    finally:
        for x in ('.obj','.log'):
            if os.path.exists(P+x): os.remove(P+x)
def segments(L,what):
    first='LAYOUT at 45347b' if what=='layout' else 'FUNC'; S=[]
    for l in L:
        if l.startswith(first): S.append([])
        if S and l!='FUNC': S[-1].append(l)
    return S
def f_merge(S):
    for l in S:
        m=re.match(r'\s+pair (-?\d+) -> (-?\d+)(.*?)  common (\d+)(?:  size (-?\d+)( MERGED)?)?',l)
        if l.startswith('PASS'): yield '  pass %s'%l.split()[-1]
        elif m and (m[4]!='0' or '-v' in sys.argv): yield '    line %s with line %s: %s equal%s%s%s'%(m[1],m[2],m[4],', size %s'%m[5] if m[5] else '',m[6] or (' not merged' if m[5] else ''),m[3])
        elif 'MERGE ' in l or 'jmp line' in l and '-v' in sys.argv: yield '    '+l.strip()
def f_layout(S):
    last=None
    for b in '\n'.join(S).split('LAYOUT at ')[1:]:
        B=[]
        for q,l in enumerate(b.split('\n')):
            m=re.match(r'\s+L(\w+)\((\d+)\):(.*)',l) or (q==0 and re.match(r'()()\w{6}(.*)',l))
            if m:
                z=re.findall(r'(?<![\w>])(\d+)c*(?= |$)',m[3]); j=re.search(r'J->(\w+)\s*$',m[3]); B.append((m[1],(z[0] if z[0]==z[-1] else z[0]+'-'+z[-1]) if z else '.',j and j[1]))
        o=[(x[1],x[2]) for x in B]; at={x[0]:x[1] for x in B}
        if o!=last: yield '  after %s, %d blocks: '%(b[:6],len(B))+' '.join(x[1]+('>'+at.get(x[2],'?') if x[2] else '') for x in B)
        last=o
def f_slots(S):
    C=[];A=[];B=[];m=None;cur=None
    for l in S:
        q=dict(re.findall(r'(\w+)=(\w+)',l))
        if l.startswith('C') and 'idx' in q: cur=q
        elif '->' in l and cur:
            k=int(l.split()[-1])
            if C and int(cur['idx'])<=int(C[-1][1]['idx']): C=[]          # C2 starts over (after more code was removed): the last round counts
            C.append((k,cur)); cur=None
        elif l.startswith('BEFORE'): m=B
        elif l.startswith('AFTER'): m=A
        elif 'set' in q and m is not None: m.append(q)
    at=0; O=[]
    was={q['set']:k for k,q in enumerate(B or A)}
    for k in range(len(A)-1,-1,-1):
        z=int(A[k]['size']); at+=z; at=(at+3)&~3 if z>=3 else at
        O.append('  %3d  top-0x%-4x size %-4d weight %-4s density %-6s was %-3s members: %s'%(k,at,z,A[k]['w'],A[k]['d'],was.get(A[k]['set'],'?'),' '.join('sym%s(%sB*%s)'%(c['off'],c['size'],c['w']) for i,c in C if i==was.get(A[k]['set'])) or '(argument or fixed)'))
    if O: yield '  %d locals in %d classes%s; the last class lies highest, offsets are estimates'%(len(C),len(A),', sorted by density (frame over 0x80)' if B else ', in order of size and weight')
    yield from O[::-1]
def f_split(S):
    n=0
    for l in S:
        if l.startswith('TRY') and 'lr0 ' in l: continue
        if l.startswith('RRBLOCK'): n+=1; continue
        yield '  '+('block %d (from the end) '%n if l.startswith('RR ') else '')+l
def f_numbers(S):
    o='';k=None
    for l in S:
        m=re.match(r'(ALLOC|FREE) (\d+) line=(\d+) ret=(\w+)',l); p=re.match(r'PICK (\w+) +lr(\d+) +prio=(-?\d+)',l)
        if m:
            if k!=(m[1],m[4]):
                if o: yield o
                o='  %s by %s:'%('taken' if m[1]=='ALLOC' else 'given back',m[4]); k=(m[1],m[4])
            o+=' %s%s@%s'%('+' if m[1]=='ALLOC' else '-',m[2],m[3]); n=re.search(r'N\w+=(\S+)',l); o+='(%s)'%n[1] if n else ''
        elif p or l.startswith('LIST'):
            if o: yield o; o='';k=None
            yield '  '+('picked lr%s prio %s -> %s'%(p[2],p[3],p[1]) if p else l)
    if o: yield o
def main():
    a=sys.argv[1:]; opt=lambda k:a[a.index(k)+1] if k in a else None; fu=opt('--func'); p=[x for i,x in enumerate(a) if x[0]!='-' and (i==0 or a[i-1]!='--func')]
    if len(p)!=2 or p[0] not in BPS: sys.exit(__doc__)
    L,fn=log(p[1],p[0],'-v' in a); S=segments(L,p[0])
    if len(S)!=len(fn): print('note: %d functions in the log, %d in the object: names may be wrong'%(len(S),len(fn)))
    n=0
    for k,s in enumerate(S):
        nm=fn[k] if k<len(fn) else '?'
        if fu and fu.lower().lstrip('0') not in nm.lower(): continue
        n+=1; print('== '+nm); print('\n'.join(s if '--raw' in a else globals()['f_'+p[0]](s)))
    if not n: sys.exit('no function matches %s; the file has: %s'%(fu,' '.join(fn)[:900]))
if __name__=='__main__': main()
