# tc.sh FILE.cpp OUTDIR "addr:act,..." [CL flags]
# Compiles FILE.cpp with the real CL/C1XX/C2 under wine, but runs C2 through tr/mytr.exe (CL's /B2 option),
# which copies the IL files to OUTDIR/il and logs the requested breakpoints to OUTDIR/dbg.log.
# Needs: VC5BIN = folder holding CL.EXE, C1.DLL, C1XX.DLL, C2.EXE, MSPDB50.DLL (default: ../bin next to this folder).
W=$(cd "$(dirname "$0")" && pwd)
VC5BIN=${VC5BIN:-$W/../../../toolchain/msvc5-sp3/BIN}   # u9: the SP3 compiler the build uses (c2trace/bin holds another C2)
export WINEDEBUG=${WINEDEBUG:--all}
f=$1; o=$2; bpl=$3; shift 3; dir=$(dirname "$f"); b=$(basename "$f" .cpp); mkdir -p "$o/il"; rm -f "$o"/il/* "$o/dbg.log" "$o/cl.out" "$dir/$b.obj"   # T9: no stale log/obj after a C1 error
wz(){ winepath -w "$1" 2>/dev/null || echo "Z:$(echo $1|tr / '\\')"; }
cd "$dir" && C2REAL="$(wz $VC5BIN/C2.EXE)" C2IL="$(wz $o/il)" C2BP="$bpl" C2WATCH="$C2WATCH" C2OUT="$(wz $o)" \
  wine "$VC5BIN/CL.EXE" /c /nologo ${@:-/O2 /GX} "/B2$(wz $W/tr/mytr.exe)" "$b.cpp" "/Fo$b.obj" >"$o/cl.out" 2>&1 || { rc=$?; cat "$o/cl.out"; exit $rc; }
