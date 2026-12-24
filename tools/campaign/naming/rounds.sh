#!/bin/bash
# rounds.sh: after virt.py: compile, repair the call sites the compiler names, again until it compiles (at most 8 rounds)
cd "$(dirname "$0")/../match_ttest"; P=../../../.venv/bin/python; L=../model_eval/work/lead
for i in 1 2 3 4 5 6 7 8; do
  $P ../naming/trial.py . --jobs 4 > $L/virt_r$i.log 2>&1; tail -1 $L/virt_r$i.log; grep -q "^0 failed" $L/virt_r$i.log && break
  cp virt_errors.json $L/virt_errors_r$i.json; o=$($P ../naming/virt.py . --round | tail -3); echo "round $i: $o"; case "$o" in "0 call sites"*) break;; esac
done
