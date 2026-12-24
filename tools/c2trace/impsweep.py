"""impsweep.py: near misses that call Windows functions through a hand-made pointer (g_X): try a real __declspec(dllimport) function instead"""
import re,os,sys
import ctrace as t,variants as V,sortmiss as S
def prelude(src):
    d=os.path.dirname(src); s=open(src,errors='replace').read(); txt=s
    for i in re.findall(r'#include "([^"]+)"',s):
        for p in (d,d+'/../include',d+'/../include/cls'):
            if os.path.exists(p+'/'+i): txt+='\n'+open(p+'/'+i,errors='replace').read(); break
    o=''
    for m in re.finditer(r'(?m)^\s*(?:extern "C"|extern)?\s*([\w \*]+?)\s*\(\s*__stdcall\s*\*+\s*(?:volatile )?(g_(\w+))\)\(([^;]*)\)',txt):
        if '#define %s '%m[2] in o or not re.search(r'\b%s\b'%m[2],s): continue
        name=re.sub(r'_[0-9A-Z]{1,8}$','',m[3]) ; ret=re.sub(r'\b(extern|static|"C")\b','',m[1]).strip()
        o+='extern "C" __declspec(dllimport) %s __stdcall I_%s(%s);\n#define %s I_%s\n'%(ret,name,m[4],m[2],name)
    return s,o
if __name__=='__main__':
    for l in open(t.H+'/w/sorted.tsv'):
        r=l.rstrip('\n').split('\t'); src=r[5]
        try: s,o=prelude(src)
        except OSError: continue
        if not o: continue
        inc=[m.end() for m in re.finditer(r'(?m)^#include[^\n]*\n|^extern "C"[^\n]*\(__stdcall[^\n]*\n',s)]; k=max(inc) if inc else 0
        f=os.path.join(os.path.dirname(src),'_imp.cpp'); open(f,'w').write(s[:k]+o+s[k:])
        e=[str(int(r[0],16)),r[1],r[2],f,'','']; x=S.one(e)
        print(r[0],'score',r[1],r[2],'B',r[3],'->',x[3],x[4][:90]); 
        if not(x[3] in('SAME','REG','OPERAND') or x[3]!=r[3]): os.remove(f)
        elif x[3]=='SAME': os.rename(f,os.path.dirname(src)+'/%s_ct.cpp'%r[0])
        else: os.remove(f)
