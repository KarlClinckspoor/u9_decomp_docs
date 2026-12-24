#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/.venv/bin:$PATH"  # repo uv venv
# render_class2.sh <id> <Class> <grep pattern> <src file> -> prompt_<id>_sonnet.md + run copy (budget 4 x methods + 2); extends a promoted class
set -e
id=$1; cls=$2; pat=$3; srcf=$4
RUN=$U9E/match_eval_${id}_sonnet
WORK=${WORK:-$U9E/model_eval/work}; mkdir -p "$WORK"
L=$WORK/cls2_$cls.txt
n=$(grep -c '^- 0x' $L); budget=$((4 * n + 2))
python3 - "$RUN" "$budget" "$id" "$cls" "$pat" "$L" "$srcf" <<'PY'
import sys
run, budget, i, cls, pat, L, srcf = sys.argv[1:]
s = open('prompt_class2.md').read()
for k, v in (('{RUNDIR}', run), ('{BUDGET}', budget), ('{CLASS}', cls), ('{GREP}', pat), ('{SRCFILE}', srcf), ('{METHODS}', open(L).read().rstrip('\n'))):
    s = s.replace(k, v)
open(f'prompt_{i}_sonnet.md', 'w').write(s)
PY
bash make_run.sh ${id}_sonnet >/dev/null
echo $budget > $RUN/BUDGET   # read by the snapshot try.py budget gate
grep -qx "$budget" $RUN/BUDGET && echo "$id: $cls, $n methods, budget $budget"
