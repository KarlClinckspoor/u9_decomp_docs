"""U9_VER=107 verobj.py FILE...   object check of whole files without linking, incl. relocation targets (names -> manifest addresses)"""
import sys,os; fs=sys.argv[1:]; sys.argv=['x','src/world/Map.cpp','TOP','','0','-1'] 
os.environ.setdefault('U9_VER','118')
src=open('tools/versweep.py').read().replace("for t in targets.split(','):","for t in []:")
exec(src)
import collections
M={}; F={}
for l in open('config/manifest.tsv' if os.environ['U9_VER']=='119' else 'config/versions/%s/manifest.tsv'%os.environ['U9_VER']):
    r=l.rstrip('\n').split('\t')
    if len(r)>=5 and r[2]!='orig_va':
        M.setdefault(r[4],int(r[2],16))
        if r[0]=='func': F[r[4]]=(int(r[2],16),int(r[3]))
def rel(p):
    d=open(p,'rb').read(); ns=struct.unpack_from('<H',d,2)[0]; st,nsy=struct.unpack_from('<II',d,8); str0=st+18*nsy; S=[];i=0
    while i<nsy:
        e=d[st+18*i:st+18*i+18]; nm=e[:8].rstrip(b'\0').decode('latin1') if e[:4]!=b'\0\0\0\0' else d[str0+struct.unpack_from('<I',e,4)[0]:].split(b'\0',1)[0].decode('latin1')
        v,sec,ty,cl,aux=struct.unpack_from('<IhHBB',e,8); S.append((nm,v,sec,ty,cl)); S+=[None]*aux; i+=1+aux
    out={}
    for s in S:
        if s and s[2]>0 and s[4]==2 and s[3]==0x20:
            o=20+40*(s[2]-1); rs,ro,rr=struct.unpack_from('<III',d,o+16); nr=struct.unpack_from('<H',d,o+32)[0]
            out[s[0]]=[(struct.unpack_from('<I',d,rr+10*k)[0]-s[1],S[struct.unpack_from('<I',d,rr+10*k+4)[0]][0],struct.unpack_from('<H',d,rr+10*k+8)[0],struct.unpack_from('<I',d,ro+struct.unpack_from('<I',d,rr+10*k)[0])[0]) for k in range(nr)]
    return out
for f in fs:
    ob='%s/oc%d.obj'%(D,os.getpid())
    q=vc5.run(['wine',vc5.CL,'/c','/nologo']+vc5.flags_for(f)+['/Iinclude',f,'/Fo'+ob])
    if q.returncode: print(f,q.stdout[-400:]); continue
    s=syms(ob); R=rel(ob); n=bad=0
    for y,(b,m) in s.items():
        if y not in F: continue
        va,sz=F[y]; o=orig(va,sz); n+=1
        k=sum(1 for i in range(sz) if i not in m and (i>=len(b) or b[i]!=o[i])); w=[]
        for off,nm,ty,add in R.get(y,[]):
            if off<0 or off+4>sz or nm not in M: 
                if 0<=off<sz and not nm.startswith(('__except_list','$','.','__real','??_C','__eh','_$')): w.append('noaddr '+nm)
                continue
            v=struct.unpack_from('<I',o,off)[0]; t=(v+va+off+4)&0xffffffff if ty==0x14 else (v-add)&0xffffffff
            if t!=M[nm]: w.append('%s %x!=%x'%(nm,t,M[nm]))
        if k or w: bad+=1; print('  BAD',hex(va),y[:60],k,w[:4])
    print(f,n,'functions',bad,'bad')
