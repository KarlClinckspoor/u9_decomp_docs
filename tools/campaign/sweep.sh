#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/.venv/bin:$PATH"  # repo uv venv
# sweep.sh: run every promoted family template over all unmatched functions of its size
# (outside the hand-written-asm rasterizer 0x453000-0x48B000) and promote what passes.
# Run from match/.  Templates: scratch/fam/fN.cpp/.tsv with their head VA.
set -u
U=$(mktemp)
python3 pool.py --tsv --top 100000 --max 2000 | grep -v '^#' | cut -f1,2 > "$U"
for x in "8 40E4D0 85" "4 65F7F0 85" "1 660640 199" "2 660520 130" "3 5EC1A0 30" "5 65F950 75" "6 637F10 91" "7 63E9B0 143" "9 63FDA0 101"; do
  set -- $x
  vas=$(python3 -c "
import sys; sys.path.insert(0, '$U9E/match'); from tumap import RASTERIZER_RANGE as R
import sys
for l in open('$U'):
    va, s = l.split()
    v = int(va, 16)
    if int(s) == $3 and not (R[0] <= v < R[1]): print(va)")
  n=$(echo $vas | wc -w)
  out=$(python3 famgen.py scratch/fam/f$1.cpp scratch/fam/f$1.tsv $2 $vas --promote fam_$(echo $2 | tr A-F a-f)_sweep.cpp 2>&1)
  echo "F$1 ($3 B, $n candidates): $(echo "$out" | grep -E '^[0-9]+/[0-9]+ passed') $(echo "$out" | grep -E '^promoted')"
done
rm -f "$U"
