"""inventory.py: best failed attempt of every unmatched function whose source file still exists -> w/inv.tsv"""
import csv,glob,os,re
H=os.path.dirname(os.path.abspath(__file__)); U=H+'/..'
vas=set()
for l in open(U+'/../config/manifest.tsv'):
    f=l.rstrip('\n').split('\t')
    if f[0]=='func': vas.add(int(f[2],16))
best={}; nosrc=0
for c in glob.glob(U+'/match*/attempts.csv'):
    d=os.path.dirname(c)
    for r in csv.DictReader(open(c,errors='replace')):
        if r.get('result') not in('FAIL','PASS'): continue
        m=re.search(r'([0-9a-fA-F]{8})',r['function'] or '')
        if not m: continue
        va=int(m[1],16)
        if va in vas: continue
        try: s=float(r['score']); z=int(float(r['size']))
        except: continue
        src=os.path.join(d,r['file'].replace('\\','/'))
        e=(s,z,src,r['function'],r['flags'],r['result'],r['insns_orig'],r['insns_cand'],os.path.exists(src))
        best.setdefault(va,[]).append(e)
out=[]
for va,L in best.items():
    L.sort(key=lambda e:(not e[8],e[0])); e=L[0]; out.append((va,)+e)
out.sort(key=lambda x:x[1])
open(H+'/w/inv.tsv','w').write(''.join('\t'.join(map(str,x))+'\n' for x in out))
print(len(out),'unmatched tried; source exists',sum(x[-1] for x in out),'; score<=120 with source',sum(x[-1] and x[1]<=120 for x in out), 'bytes',sum(x[2] for x in out if x[-1] and x[1]<=120))
