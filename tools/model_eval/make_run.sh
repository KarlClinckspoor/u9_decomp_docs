#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# make_run.sh <run_id>  ->  ../match_eval_<run_id>, a fresh copy of the snapshot
set -e
D="$U9E/match_eval_$1"
[ -e "$D" ] && { echo "$D exists; refusing to overwrite"; exit 1; }
cp -a "$U9E/match_eval_snapshot" "$D"
touch "$D/.created"
echo "$D"
