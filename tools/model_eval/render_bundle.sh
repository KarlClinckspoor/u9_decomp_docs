#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/.venv/bin:$PATH"  # repo uv venv
# render_bundle.sh <id> <head> [<head> ...] -> prompt_<id>_sonnet.md + run copy with budget 8 x families
set -e
id=$1; shift
RUN=$U9E/match_eval_${id}_sonnet
lines=""
for h in "$@"; do
  HEX=$(printf '%X' 0x$h); LO=$(printf '%08x' 0x$h)
  cs=$(awk -F'\t' -v h="$HEX" '{split($4,a," "); for (i in a) if (a[i]==h) {print $1" x "$2" B"; exit}}' families_loose.tsv)
  lines="$lines- 0x$HEX  ${cs:-?}  FUN_$LO\n"
done
n=$#; budget=$((8 * n))
WORK=${WORK:-$U9E/model_eval/work}; mkdir -p "$WORK"
printf -- "$lines" > $WORK/fam_$id.txt
python3 - "$RUN" "$budget" "$id" "$WORK" <<'PY'
import sys
run, budget, i, work = sys.argv[1:]
fams = open(f'{work}/fam_{i}.txt').read().rstrip('\n')
s = open('prompt_bundle.md').read().replace('{RUNDIR}', run).replace('{BUDGET}', budget).replace('{FAMILIES}', fams)
open(f'prompt_{i}_sonnet.md', 'w').write(s)
PY
bash make_run.sh ${id}_sonnet >/dev/null
echo $budget > $RUN/BUDGET   # read by the snapshot try.py budget gate
grep -qx "$budget" $RUN/BUDGET && echo "$id: $n families, budget $budget"
