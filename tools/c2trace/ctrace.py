"""trace.py FILE.cpp [flags] : compile with the real VC5 C2 under tracer.c, print the allocator log (w/c2.log)."""
import sys,os,subprocess
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H+'/../match'); import vc5
vc5.ensure_wineserver()
def cc(src,obj,flags=(),cl=H+'/bin/CL.EXE',log=None,raw=False,cwd=H):
    global LAST_LOG
    e=dict(vc5.ENV); e['C2LOG']=log or 'Z:'+(H+'/w/c2_%d.log'%os.getpid()).replace('/','\\')   # T10: one log per process
    LAST_LOG=e['C2LOG'][2:].replace('\\','/') if e['C2LOG'][:2].upper()=='Z:' else os.path.join(cwd,e['C2LOG'].replace('\\','/'))
    e['INCLUDE']='Z:'+(H+'/../toolchain/msvc5-sp3/INCLUDE').replace('/','\\'); e['LIB']='Z:'+(H+'/../toolchain/msvc5-sp3/LIB').replace('/','\\')
    if raw: e['C2RAW']='1'
    for x in (obj,e['C2LOG']):                     # T9: CL leaves the old .obj (and C2 the old log) after a front-end error
        q=x[2:].replace('\\','/') if x[:2].upper()=='Z:' else os.path.join(cwd,x.replace('\\','/'))
        try: os.remove(q)
        except OSError: pass
    return subprocess.run(['wine',cl,'/c','/nologo',*(flags or ['/O2','/GX']),src,'/Fo'+obj],cwd=cwd,env=e,capture_output=True,text=True,stdin=subprocess.DEVNULL,timeout=100)
if __name__=='__main__':
    raw='-r' in sys.argv; a=[x for x in sys.argv[1:] if x!='-r']
    r=cc(a[0],'w\\t.obj',a[1:],raw=raw); print(r.stdout[-800:],r.stderr[-300:],r.returncode)
    print(open(LAST_LOG).read())
