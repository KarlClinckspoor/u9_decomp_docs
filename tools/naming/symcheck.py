"""symcheck.py: which symbols that match/ links are missing in the linked copy match_ttest (after apply.py and build.py's link step)?"""
import re,os
os.chdir(os.path.dirname(os.path.abspath(__file__))+'/..')
P=lambda f:set(re.findall(r'^\s*[0-9a-f]{4}:[0-9a-f]{8}\s+(\S+)',open(f,encoding='latin1').read(),re.M)); S,O=P('match_ttest/candidate.map'),P('match/candidate.map')
R=lambda f:[l.rstrip('\n').split('\t') for l in open(f,encoding='latin1')]
m=[(x[2],x[4],y[4]) for x,y in zip(R('match/manifest.tsv'),R('match_ttest/manifest.tsv')) if len(x)>4 and x[4] in O and y[4] not in S]
print(len(S),len(O),'missing',len(m)); [print(*x) for x in m[:30]]
import sys
if '--virtual' in sys.argv:      # a method that now overrides a virtual one is virtual itself: QAE (plain) -> UAE in the manifest
    t=open('match_ttest/manifest.tsv',encoding='latin1').read(); k=0
    for h,_,s in m:
        v=s.replace('@@QAE','@@UAE',1)
        if v in S and s not in S: t=t.replace('\t'+s+'\n','\t'+v+'\n').replace('\t'+s+'\t','\t'+v+'\t'); k+=1
    open('match_ttest/manifest.tsv','w',encoding='latin1').write(t); print(k,'rows made virtual')
