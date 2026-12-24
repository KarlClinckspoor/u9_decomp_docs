"""headcheck.py NAME.h NEW.h [--list] [--only PART] : does a changed shared header change any posted code? (run from anywhere; writes w/hc_PID)
Compiles every file of match/src that reaches match/include/cls/NAME.h (also through other headers) twice, with the old and with NEW.h in
its place, and compares code, relocations and data (label and temporary numbers masked). About 1.5 s per file, 2 at a time.
Prints the files that do not compile and, for the others, the functions that change. --list only shows which files would be compiled."""
import sys,os,re,shutil,subprocess
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import ctrace as t,rowpick as R
from concurrent.futures import ThreadPoolExecutor
M=R.M; w=lambda p:'Z:'+os.path.abspath(p).replace('/','\\')
def users(name):
    inc={}; I=M+'/include/cls/'
    def of(p): return {os.path.basename(x) for x in re.findall(r'(?m)^\s*#\s*include\s*"([^"]+)"',open(p,errors='replace').read())}
    H={f:of(I+f) for f in os.listdir(I) if f.endswith(('.h','.inc'))}; H.update({f:of(M+'/include/'+f) for f in os.listdir(M+'/include') if f.endswith('.h')}); S={name}
    while True:
        n={f for f,q in H.items() if q&S}|S
        if n==S: break
        S=n
    return sorted(f for f in os.listdir(M+'/src') if f.endswith('.cpp') and of(M+'/src/'+f)&S)
def parts(o):
    mask=lambda s:re.sub(r'\$([A-Z]*)\d+',r'$\1#',s); F={}; d=mask(subprocess.run(['objdump','-drz','-M','intel',o],capture_output=True,text=True).stdout)
    for b in re.split(r'\n(?=[0-9a-f]{8} <)',d)[1:]: n=re.match(r'\w+ <(.*)>:',b)[1]; F.setdefault(n,[]).append(re.sub(r'\n+(Disassembly.*)?\Z','',b))
    x=subprocess.run(['objdump','-sr','-j','.xdata$x','-j','.rdata','-j','.data','-j','.CRT$XCU',o],capture_output=True,text=True).stdout; F['(data)']=mask(x.split('\n',3)[-1]); return F
def main():
    a=[x for i,x in enumerate(sys.argv[1:],1) if x[:2]!='--' and sys.argv[i-1]!='--only']
    if not a or len(a)<2 and '--list' not in sys.argv: sys.exit(__doc__)
    name=os.path.basename(a[0]); U=users(name)
    if '--only' in sys.argv: U=[f for f in U if sys.argv[sys.argv.index('--only')+1] in f]
    if not os.path.exists(M+'/include/cls/'+name): sys.exit('match/include/cls/%s does not exist'%name)
    print('%d files use %s'%(len(U),name))
    if '--list' in sys.argv: print('\n'.join(U)); return
    D=os.path.normpath(t.H+'/w/hc_%d'%os.getpid()); os.makedirs(D); shutil.copytree(M+'/include',D+'/include',copy_function=os.symlink); os.remove(D+'/include/cls/'+name); shutil.copy(a[1],D+'/include/cls/'+name)
    def one(f):
        o=[D+'/%s_%s.obj'%(f[:-4],v) for v in 'ab']; fl=R.flags(M+'/src/'+f)
        for q,i in zip(o,('include',D+'/include')):
            r=t.cc(w(M+'/src/'+f),w(q),fl+['/I'+(i if i=='include' else w(i))],cwd=M,cl=t.vc5.CL,log=w(q+'.log'))
            if r.returncode: return f,'NO COMPILE with the %s header: '%('old' if i=='include' else 'new')+' '.join(l.split(') :')[-1] for l in r.stdout.splitlines() if 'error' in l)[:300]
        A,B=map(parts,o); [os.remove(q) for q in o]; bad=[k for k in A if A[k]!=B.get(k)]+['+'+k for k in B if k not in A]
        return f,'CHANGED: '+' '.join(bad[:8])+(' and %d more'%(len(bad)-8) if len(bad)>8 else '') if bad else ''
    n=0
    try:
        with ThreadPoolExecutor(2) as ex:
            for f,m in ex.map(one,U):
                n+=not m
                if m: print(f,m,flush=True)
    finally: shutil.rmtree(D,ignore_errors=True)
    print('%d of %d files give the same code'%(n,len(U)))
if __name__=='__main__': main()
