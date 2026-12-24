#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/.venv/bin:$PATH"  # repo uv venv
# sweep2.sh DIR: every template DIR/<HEX>.cpp (+ .tsv) over all unmatched functions of its size
# (asm rasterizer 0x453000-0x492000 excluded); promotes passes into src/fam_<hex>_sweep.cpp.
set -u
D=$1; U=$(mktemp)
python3 pool.py --tsv --top 100000 --max 2000 | grep -v '^#' | cut -f1,2 > "$U"
for c in $D/*.cpp; do
  h=$(basename $c .cpp); size=$(awk -F'\t' '$1=="func"{print $4; exit}' $D/$h.tsv)
  vas=$(python3 -c "
import sys; sys.path.insert(0, '$U9E/match'); from tumap import RASTERIZER_RANGE as R
for l in open('$U'):
    va, s = l.split(); v = int(va, 16)
    if int(s) == $size and not (R[0] <= v < R[1]): print(va)")
  [ -z "$vas" ] && continue
  out=$(python3 famgen.py $c $D/$h.tsv $h $vas --promote fam_$(echo $h | tr A-F a-f)_sweep.cpp 2>&1)
  p=$(echo "$out" | grep -E '^[0-9]+/[0-9]+ passed'); r=$(echo "$out" | grep -E '^(promoted|PROMOTE)' | cut -c1-80)
  case "$p" in 0/*|"") ;; *) echo "$h ($size B): $p $r";; esac
done
rm -f "$U"
