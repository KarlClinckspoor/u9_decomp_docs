"""flagtest.py 'FLAGS' FILE.cpp... (names in match/src): which matched functions of these files change with extra flags (loose comparison)"""
import sys,os,ctrace as t,variants as V
fl=sys.argv[1].split(); M=t.H+'/../match'; rows={}
for l in open(M+'/manifest.tsv'):
    r=l.rstrip('\n').split('\t')
    if r[0]=='func' and len(r)>4: rows[r[4].lstrip('_')]=(r[2],r[3])
ok=bad=0
for f in sys.argv[2:]:
    ob=t.H+'/w/ft.obj'; zp=lambda p:'Z:'+os.path.abspath(p).replace('/','\\'); q=[]
    for x in ([],fl):
        r=t.cc(zp(M+'/src/'+f),zp(ob),t.vc5.flags_for(M+'/src/'+f)+x+['/Iinclude'],cwd=M,cl=t.vc5.CL); 
        if r.returncode: print(f,'ERR',r.stdout[-200:]); break
        q.append(V.obj(ob))
    if len(q)<2: continue
    sys.stdout.flush()
    for k,c in q[0].items():
        h=rows.get(k.lstrip('_'))
        if not h: continue
        try: o=V.orig(h[0],int(h[1])); a=V.cmp(o,c)[0]; b=V.cmp(o,q[1][k])[0]
        except (ValueError,KeyError): continue
        if a==0:
            if b: bad+=1; print('  breaks',h[0],h[1],k[:60],b)
            elif c!=q[1][k]: ok+=1; print('  still matches, code changed',h[0])
            else: ok+=1
print('flags',fl,'still match',ok,'break',bad)
