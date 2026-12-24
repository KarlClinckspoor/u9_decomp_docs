"""quick.py HEX FILE.cpp [FILE2.cpp ..] [--full] [--ours: both listings side by side]   (env QFN=name part: compare that function) : fast check without a budget (about 1 s per file; does not link, does not count as PASS).
Prints the number of differing instructions, operand faults in lines that look equal (wrong number, literal, branch or switch table:
operands.py; "0 differ" with faults is not a match), the exception map when it differs, hints (which known
compiler rule the difference points to) and a short listing (- original, + ours). At 0 differences run try.py to get the PASS.
With 1..6 differences and a single file it also tries: a function in front, unused declarations in front, /Oa, and says what helps."""
import sys,os,re,json,difflib
CWD=os.getcwd(); sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import ctrace as t,variants as V,classify as C,ehread as E
from tbatch import jumps
import mcheck,rowpick as R,operands as OP
zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\')
def size_of(h):
    try:
        import fnindex; s = fnindex.size(int(h, 16))
        if s is not None: return s          # index first, export as fallback
    except ImportError: pass
    for l in open(t.H+'/../../reference/export/funcs.jsonl',errors='replace'):
        if h.lower() in l[:400].lower():
            m=json.loads(l); a=m.get('va') or m.get('address') or m.get('addr') or m.get('entry'); a=a if isinstance(a,int) else int(str(a),16)
            if a==int(h,16): return int(m['size'])
def comp(src,ob,fl):
    fl=list(fl)+[x for x in t.vc5._marker_flags(os.path.abspath(src)) if x not in fl]   # honour // vc5flags: with relative paths too
    return t.cc(zp(src),zp(ob),list(dict.fromkeys(fl))+['/Iinclude'],cwd=CWD,cl=t.vc5.CL)
def rowsym(h,src): return R.rowsym(int(h,16),src)   # T11: rowpick.py
NOTE=[]
def rowfiles(src): return R.rowfiles(src)
def best(h,size,ob,src=''):
    if src: V.add_rows(rowfiles(src))            # T1: their symbols map to original addresses
    o=V.orig(h,size); pool,note=R.pick(int(h,16),size,V.obj(ob),src)   # T11: one rule for which function is the row
    if note: NOTE.append(note)
    b=R.best(o,pool,V.cmp)
    return b and (b[0],b[1],b[2])+b[3][3:6]
def main():
    a=[x for x in sys.argv[1:] if x[:2]!='--']; full='--full' in sys.argv; h=a[0].upper().lstrip('0').replace('X',''); size=size_of(h)
    if not size: sys.exit('no function starts at '+h)
    for f in a[1:]:
        ob=t.H+'/w/q_%d.obj'%os.getpid(); fl=R.flags(f); r=comp(f,ob,fl)
        if r.returncode: print(f,'COMPILE ERROR\n'+'\n'.join(l for l in r.stdout.splitlines() if 'error' in l)[:1200]); continue
        del NOTE[:]; b=best(h,size,ob,f)
        if not b: print(f,'no function found'); continue
        n,k,c,A,B,m=b; j=jumps(h,size,c,A,B); FA,NT,_=OP.check(h,size,ob,k,A,B,m); print('%s: %s: %d of %d instructions differ%s%s'%(f,k,n,len(A),', %d branches go to another place'%j if j>0 else '',', %d OPERAND FAULTS in lines that look equal'%len(FA) if FA else ''))   # 2026-12-23: constants, branches, tables
        for q in FA[:12]: print('  '+q[1])
        if len(FA)>12: print('  ... %d more (operands.py)'%(len(FA)-12))
        V.cmp(V.orig(h,size),c)                     # sets V.UNROWED for the chosen function
        if V.UNROWED[0]: NOTE.append('%d line(s) match only if our symbols without a row are the original\'s addresses (counted as equal): add their rows (autorows.py); try.py checks them'%V.UNROWED[0])
        for q in NOTE: print('  note:',q)
        kd,_,H=C.hints(h,size,f,ob); x=E.Obj(ob); ea=E.ehmap(E.Exe(),int(h,16)); eb=E.ehmap(x,x.fn[k]) if k in x.fn else None
        if n==0 and j<=0 and not FA and E.shape(ea)==E.shape(eb): print('  IDENTICAL instructions: now run try.py'); os.remove(ob); continue
        for q in NT[:4]: print('  note:',q)
        for q in H:
            if not (FA and q.startswith('SOLVED')): print('  hint:',q)
        try:
            import argcheck
            for q in argcheck.of_object(ob,k,f)[:6]: print('  hint:',q)
        except Exception as e: print('  (argcheck skipped: %r)'%e)
        if E.shape(ea)!=E.shape(eb): print('  exception map, original:'); E.show(ea); print('  ours:'); E.show(eb)
        if eb:
            rows=''.join(open(z,errors='replace').read() for z in ['manifest.tsv']+[os.path.join(os.path.dirname(f) or '.',q) for q in os.listdir(os.path.dirname(f) or '.') if q.endswith('.tsv')])
            for _,tx in eb:
                for nm in re.findall(r'-> (\?\?1\w+@@\w+)',str(tx)):
                    if nm not in rows: print('  WARNING: the cleanup calls %s, which has no row: add a stub row (an ElemSlot-like destructor is 00401DE0), or try.py fails on the funclets'%nm)
        out=[]
        for g,i1,i2,j1,j2 in m.get_opcodes():
            if g=='equal': out.append('   #%d-%d same%s'%(i1,i2-1,': '+' ; '.join(A[max(i1,i2-2):i2]) if i2>i1 else ''))
            else:
                if i2>i1: out.append('   - #%d: '%i1+' ; '.join(A[i1:i2]))
                if j2>j1: out.append('   + '+' ; '.join(B[j1:j2]))
        if '--ours' in sys.argv:   # both listings side by side, numbered like the diff
            print('   %-4s %-46s %s'%('#','original','ours'))
            for q in range(max(len(A),len(B))): print('   %-4d %-46s %s'%(q,(A[q] if q<len(A) else '')[:46],B[q] if q<len(B) else ''))
        out=[x if full else x[:260] for x in out]; print('\n'.join(out if full or len(out)<=45 else out[:45]+['   ... %d more lines (--full)'%(len(out)-45)]))
        if 0<n<=6 and len(a)==2 and not os.environ.get('QNOAUTO'):      # 9 more compiles: only when a single file is checked (pads.py sets QNOAUTO)
            s=open(f,errors='replace').read(); inc=[q.end() for q in re.finditer(r'(?m)^#include[^\n]*\n',s)]; at=inc[-1] if inc else 0; res=[]
            for nm,fx,pre in [('/Oa',['/Oa'],'')]+[('a function + %d unused typedefs in front'%q,[],'void zpad_%s(){}\n'%h+''.join('typedef int zd%d;\n'%z for z in range(q))) for q in (0,4,8,12,16,20,24,32)]:
                g=os.path.join(os.path.dirname(f),'_q_%d.cpp'%os.getpid()); open(g,'w').write(s[:at]+pre+s[at:]); r=comp(g,ob,fl+fx); os.remove(g)
                if not r.returncode:
                    w=best(h,size,ob)
                    if w: res.append((w[0],nm))
            if res and min(res)[0]<n: print('  automatic variants: best is %d differences with: %s'%min(res))
            else: print('  automatic variants (/Oa, padding, unused declarations): no help')
        if os.path.exists(ob): os.remove(ob)
if __name__=="__main__": main()
