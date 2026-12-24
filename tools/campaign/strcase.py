import re,glob,os
def cases(f):
    t=re.sub(r'//.*|/\*.*?\*/','',open(f).read()); r=[]; cur=None
    for l in t.split('\n'):
        m=re.match(r'    case (\d+|0x\w+):',l)
        if m: cur=(int(m[1],0),[]); r.append(cur)
        elif re.match(r'    default:',l): cur=None
        if cur:
            for x in re.findall(r'\bs_(7[0-9A-F]{5})\b',l): cur[1].append(int(x,16))
    return [(c,v) for c,v in r if v]
def lis(a):   # longest strictly increasing run (subsequence)
    import bisect; b=[]
    for x in a:
        i=bisect.bisect_left(b,x); b[i:i+1]=[x]
    return len(b)
def stat(c):
    a=[max(v) for _,v in c]; ov=0
    iv=sorted((min(v),max(v),k) for k,v in c)
    ov=sum(iv[i+1][0]<iv[i][1] for i in range(len(iv)-1))
    return len(a),lis([-x for x in a]),lis(a),ov
for f in ('match_eval_O15a_sonnet/scratch/662120.cpp','match_eval_O4a_sonnet/scratch/662120_best.cpp','match_eval_O15a_sonnet/scratch/6760E0.cpp','match_eval_O4a_sonnet/scratch/6760E0_best.cpp'):
    c=cases(f); print(f[11:15],os.path.basename(f),'cases w/ strings, longest descending, longest ascending, overlapping ranges:',stat(c))
c=cases('match_eval_O15a_sonnet/scratch/662120.cpp')
print('source order now :',[k for k,_ in c]); print('by address, high->low:',[k for k,v in sorted(c,key=lambda x:-max(x[1]))])
T=[]
for f in glob.glob('match/src/*.cpp'):
    if 'conv_base.h' in open(f,errors='replace').read():
        c=cases(f)
        if len(c)>=8: n,d,a,o=stat(c); T.append((d/n,a/n,n,os.path.basename(f)))
T.sort(reverse=True); print(len(T),'files; share of cases in descending order: median %.2f'%T[len(T)//2][0],'all in order:',sum(t[0]==1 for t in T),'; ascending median %.2f'%sorted(t[1] for t in T)[len(T)//2]); print(T[:4],T[-4:])
