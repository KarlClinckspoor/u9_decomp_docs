#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/.venv/bin:$PATH"  # repo uv venv
# twin_all.sh <Class> : after promoting a class, run twins.py and instantiate every twin of that
# class's methods with twin_class.py templates (no per-member edits). Prints PASS counts and the
# heads whose twins need FAMIMM edits (famgen --plan lists the varying constants).
set -u
cls=$1; lc=$(echo $cls | tr A-Z a-z)
cd $U9E/match
H=include/cls/$cls.h; S=src/cls_$lc.cpp
python3 ../model_eval/twins.py
mkdir -p scratch/tw2
while IFS=$'\t' read h nm s c vs; do
  sym=$(awk -F'\t' -v v=00$h -v c="$cls" '$3==v && $1=="func" && index($5, "@" c "@@") {print $5; exit}' manifest.tsv)
  [ -n "$sym" ] || continue
  m=${sym#\?}; m=${m%%@*}       # method name from the mangled symbol: ?vf014@Cls@@... -> vf014
  S=$(grep -l "\b$cls::$m(" src/*.cpp | grep -v /cls_stubs_ | head -1); [ -n "$S" ] || { echo "$h: no source file ($cls::$m)"; continue; }
  python3 ../model_eval/twin_class.py $H $cls $S $h --method $m > scratch/tw2/$h.cpp 2>/dev/null || { echo "$h: no body found ($cls::$m)"; continue; }
  sed -i '1a // @member' scratch/tw2/$h.cpp
  awk -F'\t' -v v=00$h '$3==v && $1=="func"' manifest.tsv | sed "s/@$cls@@/@K$h@@/; s/\tFUN_00\(......\)\t/\tFUN_00$h\t/I" > scratch/tw2/$h.tsv
  for v in $vs; do
    r=$(python3 famgen.py scratch/tw2/$h.cpp scratch/tw2/$h.tsv $h $v --promote tw2_$(echo $v | tr A-F a-f).cpp 2>&1)
    case "$r" in *"promoted 1"*) echo "$h -> $v: PASS";; *) echo "$h -> $v: FAIL $(echo "$r" | grep -E 'FAIL|COMPILE' | head -1 | cut -c1-80)";; esac
  done
done < ../model_eval/twins.tsv
