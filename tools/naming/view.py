"""view.py LANE [N]        next N (default 25) functions of the lane that have no row yet: source, callers, callees, texts
view.py HEX [HEX..] [--full]  the same for single functions of any lane (long bodies are cut unless --full)
view.py --who HEX         who calls / uses a function or a data address (names)
view.py --class NAME      all functions of a class with their slots and names
view.py --find TEXT       functions whose texts, name, comment or source contain TEXT
view.py --left LANE       how much is left"""
import os,re,sys,json,glob
H=os.path.dirname(os.path.abspath(__file__)); D=json.load(open(H+'/db.json')); L=json.load(open(H+'/lanes.json')) if os.path.exists(H+'/lanes.json') else {}
def rows():
    P={}
    for f in sorted(glob.glob(H+'/proposed/*.tsv')):
        for l in open(f,encoding='utf-8'):
            r=l.rstrip('\n').split('\t')
            if re.match(r'[0-9A-F]{6}$',r[0]) and len(r)>=6: P[r[0]]=r
    return P
P=rows()
def nm(h):
    if h in P and P[h][2]!='-': return (P[h][1]+'::' if P[h][1] not in('','-') else '')+P[h][2]
    r=D.get(h); return (r['cls']+'::' if r and r['cls'] and '_00' not in r['name'][-9:-7] else '')+r['name'] if r else h
def show(h,full=False):
    r=D[h]; print('\n### %s  %s  class %s  %d B  %s%s'%(h,r['name'],r['cls'] or '-',r['size'],r['grp'],'  slot '+' '.join(r['slots'])+(' (+%d more)'%(r['nslots']-8) if r['nslots']>8 else '') if r['slots'] else ''))
    if h in P: print('NAMED:',' | '.join(P[h][1:]))
    c=r['callers']; print('callers(%d): %s'%(len(c),', '.join('%s %s'%(x,nm(x)) for x in c[:8]))); print('callees: '+', '.join('%s %s'%(x,nm(x)) for x in r['callees'][:24]))
    if r['texts']: print('texts:',' | '.join(repr(t[:70]) for t in r['texts'][:10]))
    if r['globals']: print('globals:',' '.join(r['globals'][:10]))
    b=r['body'] or '(no C++ body: %s; see match/src/%s.cpp or the assembly)'%(r['sym'],r['obj'])
    if len(b)>9000 and not full: b=b[:6000]+'\n... %d more characters, view.py %s --full'%(len(b)-6000,h)
    print(b)
def main():
    a=sys.argv[1:]; 
    if not a: sys.exit(__doc__)
    full='--full' in a; a=[x for x in a if x!='--full']
    if a[0]=='--who':
        h=a[1].upper().replace('0X','').lstrip('0'); print(', '.join('%s %s'%(k,nm(k)) for k,r in D.items() if h in r['callees'] or h in r['globals'])[:6000])
    elif a[0]=='--class':
        for k,r in D.items():
            if r['cls']==a[1] or (k in P and P[k][1]==a[1]): print(k,nm(k),r['size'],' '.join(r['slots'][:3]),P[k][3][:90] if k in P else '')
    elif a[0]=='--find':
        for k,r in D.items():
            if a[1].lower() in ' '.join(r['texts']+[r['name'],r['cls'],r['body'] or '']+P.get(k,[])).lower(): print(k,nm(k),r['size'],P[k][3][:80] if k in P else '')
    elif a[0]=='--left' or a[0] in L:
        n=a[-1] if a[0]=='--left' else a[0]; T=[h for h in L[n] if h not in P]
        print('%s: %d of %d left, %d KB of source'%(n,len(T),len(L[n]),sum(len(D[h]['body'] or '') for h in T)//1000))
        if a[0]!='--left':
            for h in T[:int(a[1]) if len(a)>1 else 25]: show(h)
    else:
        for h in a: show(h.upper().replace('0X','').lstrip('0'),full)
if __name__=='__main__': main()
