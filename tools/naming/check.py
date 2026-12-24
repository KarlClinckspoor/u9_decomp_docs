"""check.py LANE: format, coverage, unique names of proposed/LANE.tsv (all lanes together for uniqueness)."""
import sys,re,collections; sys.argv[1:2]=sys.argv[1:2]; import view
n=sys.argv[1]; bad=[]; seen=collections.defaultdict(list)
for h,r in view.P.items():
    if r[2]!='-': seen[(r[1],r[2])].append(h)
mine=set(view.L[n]); have=0; c=collections.Counter()
for i,l in enumerate(open(view.H+'/proposed/%s.tsv'%n,encoding='utf-8'),1):
    r=l.rstrip('\n').split('\t')
    if r[0]=='address': continue
    if len(r)!=6: bad.append('line %d: %d columns, need 6'%(i,len(r))); continue
    h,cl,nm,com,conf,ev=r
    if h not in view.D: bad.append('%s: unknown address'%h); continue
    if h not in mine: bad.append('%s: not in this lane'%h)
    have+=h in mine; c[conf if nm!='-' else 'unnamed']+=1
    if nm=='-': continue
    if not re.match(r'~?[A-Z]\w*$',nm) and not nm.startswith('operator'): bad.append('%s: name %r is not CamelCase'%(h,nm))
    if nm!=cl and re.search(r'Unk|Maybe|Something|Stuff|[0-9A-F]{6}|^(FUN|Func|Sub|Do|Handle|Process|Helper)\d*$',nm): bad.append('%s: empty name %r'%(h,nm))
    if cl!='-' and not re.match(r'[A-Z]\w*$',cl): bad.append('%s: class %r'%(h,cl))
    if conf not in('H','M'): bad.append('%s: confidence %r (H or M; otherwise name -)'%(h,conf))
    if len(com)<8: bad.append('%s: comment too short'%h)
    if len(seen[(cl,nm)])>1 and nm!=cl: bad.append('%s: %s::%s is also %s (overloads: add what differs, e.g. ByName)'%(h,cl,nm,[x for x in seen[(cl,nm)] if x!=h][:3]))
print('%d of %d rows; %s'%(have,len(mine),dict(c))); print('\n'.join(bad[:60]) or 'OK')
