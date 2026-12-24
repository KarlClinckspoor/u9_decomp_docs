cd "$(dirname "$0")"; uv run python - <<'P'
import ctrace as t,subprocess
r=t.cc('tracer.c','w\\tracer.obj',['/O1'],cl=t.H+'/../../toolchain/msvc5-sp3/BIN/CL.EXE'); print(r.stdout[-900:],r.returncode)
e=dict(t.vc5.ENV); e['LIB']='Z:'+(t.H+'/../../toolchain/msvc5-sp3/LIB').replace('/','\\')
r=subprocess.run(['wine',t.vc5.LINK,'/nologo','w\\tracer.obj','/out:bin\\C2.EXE','kernel32.lib'],cwd=t.H,env=e,capture_output=True,text=True,stdin=subprocess.DEVNULL); print(r.stdout[-900:],r.returncode)
P
