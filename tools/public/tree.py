"""tree.py OUTDIR: docs/SOURCE_TREE.md (folders of the source, with counts) and data/source_tree.txt (every file). Names only, no line of source."""
import os,re,sys,collections
H=os.path.dirname(os.path.abspath(__file__)); U=os.path.dirname(os.path.dirname(H))
ABOUT={'activity':'daily life of the NPCs: walking to work, sleeping, sitting','actor':'people: NPC records, the Avatar, appearance, inventory','ai':'behavior of creatures and people','animation':'animation files and playback','combat':'attacks, damage, weapons, armor, projectiles','conversation':'talks: one class for each person, plus the reply menu','debug':'debug drawing, profiler','effects':'particles and weapon trails','game':'start, main loop, clock, global objects','input':'key commands, mouse','io':'files, archives (FLX), settings','light':'lights, weather, sky','magic':'spells and rituals','math':'vectors, matrices, rotations, random numbers','mesh':'3D models','movement':'movement of people, creatures, ships; path finding','movie':'movie window','ofc':'window library of the developers','physics':'collision','process':'scheduler: everything that lasts is a process','render':'camera, pictures, common part of the renderers','render/directx6':'Direct3D 6 renderer','render/directx7':'Direct3D 7 renderer','render/glide':'Glide renderer (3dfx)','render/software':'software renderer','sound':'sound effects, speech, music','ui':'windows, books, text, buttons','usecode':'items that do something: doors, levers, keys','util':'lists and other small helpers','world':'maps, objects, ground, rooms, triggers'}
def rd(p): return open(p,encoding='latin1').read()
def main(out):
    C={}
    for l in open(U+'/config/functions.tsv',encoding='utf-8',newline=''):
        r=l.split('\t')
        if re.match(r'[0-9A-F]{8}$',r[0]) and r[2].strip().isdigit(): C[int(r[0],16)]=int(r[2])
    D=collections.defaultdict(lambda:[0,set()]); L=[]; I=collections.Counter()
    for top in('src','include','stubs','asm'):
        for p,ds,fs in os.walk(U+'/'+top):
            ds.sort()
            for f in sorted(fs):
                q=os.path.relpath(p+'/'+f,U); L.append(q); d=os.path.dirname(q)
                if top=='src': D[d[4:]][0]+=1; D[d[4:]][1]|={int(x,16) for x in re.findall(r'^// ([0-9A-F]{6}) ',rd(p+'/'+f),re.M)}&set(C)
                elif top=='include': I['include/'+d[8:]]+=1
                else: I[top]+=1
    T=['# The source tree','','The reconstructed source of `u9.exe` is in a repository of its own, [u9_decomp](https://github.com/KarlClinckspoor/u9_decomp). This page shows how it is organised. It is made by [tree.py](../tools/public/tree.py) from the real folders.','',
       'A file is named after its class and, if it holds one function, after that function. A number in a name is the address in the program. The names are ours; the original file names are not known.','','```','u9exe/','├── src/        the program, by subsystem (table below)','├── include/    class declarations, in the same folders','├── stubs/      placeholders that the linker needs, not part of the program','├── asm/        tables between the functions, and unused code as bytes (the hand-written assembly is in src/render/software)','├── config/     lists: symbols with address and size, functions, names','├── tools/      build, comparison, emulator checks (most are in this repository too)','├── tests/      recorded inputs for the behavior check','├── versions/   makes the other versions of the program from 1.19f','├── port/       the clang build and the Linux port (in u9_decomp)','├── docs/       notes','├── reference/  reports and the first decompiler export','├── Makefile    make build, make check','└── build/      results, not stored','```','','## `src/` by subsystem','',
       '| Folder | Content | Files | Functions | KB of code |','|---|---|--:|--:|--:|']
    n=[0,0,0]
    for d in sorted(D):
        f,s=D[d]; b=sum(C[a] for a in s); n=[n[0]+f,n[1]+len(s),n[2]+b]; T.append('| `%s/` | %s | %d | %s | %d |'%(d,ABOUT.get(d,''),f,format(len(s),','),round(b/1024)))
    T+=['| **all** | | **%s** | **%s** | **%s** |'%(format(n[0],','),format(n[1],','),format(round(n[2]/1024),',')),'','The functions are counted by their description lines; about 200 functions without one are missing here. There are also %s class headers in `include/`, %s placeholder files in `stubs/`, and %d assembly files.'%(format(sum(v for k,v in I.items() if k not in('stubs','asm')),','),format(I['stubs'],','),I['asm']),'','Why so many files, and several headers for one class? The old compiler lets the number and order of declarations influence its choice of registers. Files were matched one by one, each with the declarations that give the right bytes. Files of a class were joined afterwards wherever that changed no byte.','','Every file is listed in [data/source_tree.txt](../data/source_tree.txt).','']
    os.makedirs(out+'/docs',exist_ok=True); os.makedirs(out+'/data',exist_ok=True); open(out+'/docs/SOURCE_TREE.md','w',encoding='utf-8').write('\n'.join(T))
    B=[]; last=[]
    for q in L:
        *d,f=q.split('/')
        for i,x in enumerate(d):
            if last[:i+1]!=d[:i+1]: B.append('  '*i+x+'/'); 
        last=d; B.append('  '*len(d)+f)
    open(out+'/data/source_tree.txt','w',encoding='utf-8').write('\n'.join(B)+'\n'); return n
if __name__=='__main__': print(main(sys.argv[1]))
