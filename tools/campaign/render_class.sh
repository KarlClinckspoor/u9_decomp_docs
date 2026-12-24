#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/.venv/bin:$PATH"  # repo uv venv
# render_class.sh <id> <Class> <grep pattern> -> prompt_<id>_sonnet.md + run copy (budget 3 x methods + 2)
set -e
id=$1; cls=$2; pat=$3
RUN=$U9E/match_eval_${id}_sonnet
WORK=${WORK:-$U9E/model_eval/work}; mkdir -p "$WORK"
L=$WORK/cls_$cls.txt
n=$(grep -c '^- 0x' $L); budget=$((3 * n + 2))   # +2 reserved for the final re-check (P5)
python3 - "$RUN" "$budget" "$id" "$cls" "$pat" "$L" <<'PY'
import sys
run, budget, i, cls, pat, L = sys.argv[1:]
s = open('prompt_class.md').read()
for k, v in (('{RUNDIR}', run), ('{BUDGET}', budget), ('{CLASS}', cls), ('{GREP}', pat), ('{METHODS}', open(L).read().rstrip('\n'))):
    s = s.replace(k, v)
open(f'prompt_{i}_sonnet.md', 'w').write(s)
PY
bash make_run.sh ${id}_sonnet >/dev/null
echo $budget > $RUN/BUDGET   # read by the snapshot try.py budget gate
grep -qx "$budget" $RUN/BUDGET && echo "$id: $cls, $n methods, budget $budget"
