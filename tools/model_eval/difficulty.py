"""difficulty.py: miss rate of worker functions by size and code pattern (run from match/; read-only)."""
import sys,glob,csv,re,math,collections
sys.path.insert(0,'.')
import mcheck
F={}
for p in glob.glob('../match_eval_Z*_sonnet/attempts.csv'):
    n=collections.defaultdict(set)
    for r in csv.DictReader(open(p)):
        if (r['note'] or '').startswith('lead'): continue
        m=re.fullmatch(r'fun_([0-9a-f]{8})',(r['function'] or '').lower())
        if not m or not r['size']: continue
        d=F.setdefault(m[1],dict(size=int(r['size']),ok=False,runs=0))
        n[m[1]].add((r['time'],r['file'])); d['ok']|=r['result']=='PASS'
    for k,v in n.items(): F[k]['runs']+=len(v)
def feats(va,size):
    ins=[i for i in mcheck.disasm(mcheck.ORIG,va,va+size)]
    T=[i[2] for i in ins]; t='\n'.join(T); n=len(T)
    c=lambda rx:len(re.findall(rx,t,re.M))
    back=sum(1 for i in ins if (m:=re.match(r'j\w+\s+0x([0-9a-f]+)',i[2])) and va<=int(m[1],16)<=i[0])
    regs=sum(bool(c(r'^push\s+'+x+r'$')) for x in('ebx','esi','edi','ebp'))
    return dict(float_any=c(r'^f(?!s:)')>0, float_cmp=c(r'^fn?stsw|^fcom')>0, fxch=c(r'^fxch')>0, float_div_int=c(r'^fi(div|mul|add|sub)')>0, ftol_like=c(r'^fild')>0,
      loop=back>0, loops2=back>1, eh_frame=c(r'fs:0x0')>0, switch_table=c(r'^jmp\s+DWORD PTR \[')>0, import_call=c(r'^call\s+DWORD PTR ds:')>0,
      virtual_call=c(r'^call\s+DWORD PTR \[e')>0, many_calls=c(r'^call')>=6, no_calls=c(r'^call')==0, all4regs=regs==4, byte_setcc=c(r'^set')>0,
      idiv=c(r'^i?div')>0, imul=c(r'^i?mul')>0, rep_str=c(r'^rep')>0, stack_locals=c(r'^sub\s+esp,')>0, byteword_ops=c(r'\b(al|bl|cl|dl|ax|bx|cx|dx)\b')>0, multi_ret=c(r'^ret')>1)
rows=[]
for k,d in F.items():
    try: rows.append((d,feats(int(k,16),d['size'])))
    except Exception as e: pass
print('functions',len(rows),'missed',sum(not d['ok'] for d,_ in rows))
B=[(0,50),(50,100),(100,200),(200,300),(300,550),(550,1100),(1100,99999)]
b=lambda s:next(i for i,(a,z) in enumerate(B) if a<s<=z)
tot=collections.Counter(b(d['size']) for d,_ in rows); bad=collections.Counter(b(d['size']) for d,_ in rows if not d['ok'])
for i,(a,z) in enumerate(B):
    rr=[d['runs'] for d,_ in rows if b(d['size'])==i]
    if tot[i]: print(f'{a}-{z} B: {tot[i]} tried, {100*bad[i]/tot[i]:.0f}% missed, avg runs {sum(rr)/len(rr):.1f}')
print('feature | n | missed% | expected% from size | ratio | z | avg runs vs same-size')
out=[]
runavg={i:sum(d['runs'] for d,_ in rows if b(d['size'])==i)/tot[i] for i in tot}
for f in rows[0][1]:
    S=[d for d,x in rows if x[f]]
    if len(S)<12: out.append((0,f,len(S),0,0,0,0)); continue
    o=sum(not d['ok'] for d in S); ps=[bad[b(d['size'])]/tot[b(d['size'])] for d in S]; e=sum(ps); v=sum(p*(1-p) for p in ps)
    out.append((o/e if e else 0,f,len(S),100*o/len(S),100*e/len(S),(o-e)/math.sqrt(v) if v else 0,sum(d['runs'] for d in S)/sum(runavg[b(d['size'])] for d in S)))
for r in sorted(out,reverse=True): print(f'{r[1]:14} {r[2]:4} {r[3]:5.1f} {r[4]:5.1f}  x{r[0]:.2f} z={r[5]:+.1f} runs x{r[6]:.2f}')
import itertools
print('-- small (<=300B) misses by features'); 
mis=[x for d,x in rows if not d['ok'] and d['size']<=300]; print(len(mis),collections.Counter(f for x in mis for f,v in x.items() if v).most_common(8)); print('none of float/loop/import/byte_setcc/all4regs:',sum(not(x['float_any'] or x['loop'] or x['import_call'] or x['byte_setcc'] or x['all4regs']) for x in mis))
for combo in (('float_any','loop','import_call'),):
    for lab,sel in (('has any of '+'/'.join(combo),True),('has none',False)):
        S=[d for d,x in rows if any(x[c] for c in combo)==sel]
        for lo,hi in ((0,300),(300,1100)):
            q=[d for d in S if lo<d['size']<=hi]; print(lab,f'{lo}-{hi}B',len(q),f"{100*sum(not d['ok'] for d in q)/max(1,len(q)):.0f}% missed")
