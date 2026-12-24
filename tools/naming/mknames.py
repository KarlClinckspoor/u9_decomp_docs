"""mknames.py: write index/names.tsv (address, class, name, confidence, what it does) from proposed/, decisions.tsv and slots.tsv. index/functions.tsv keeps its FUN_ names: the tools use them as keys."""
import os,sys; H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H); import apply
N,C=apply.load(); L=['address\tclass\tname\tconfidence\tcomment']; k=0
for h in sorted(N):
    r=N[h]; k+=r[2]!='-'; L.append('\t'.join([h,C.get(r[1],r[1]),r[2],r[4],r[3]]))
open(H+'/../index/names.tsv','w',encoding='utf-8').write('\n'.join(L)+'\n'); print(len(N),'functions,',k,'named,',len(C),'classes renamed')
