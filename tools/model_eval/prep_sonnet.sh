#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# prep_sonnet.sh <id>  run dir + prompt + runs_q row for a Sonnet (Claude Code subagent) run
set -e; cd $U9E/model_eval
bash make_run.sh $1_sonnet >/dev/null; bash render_q.sh $1 sonnet
name=$(awk -F'\t' -v id="$1" '$1==id{print $5}' targets_q.tsv); tier=$(awk -F'\t' -v id="$1" '$1==id{print $2}' targets_q.tsv)
printf '%s_sonnet\tsonnet\t%s\t%s\t%s\n' "$1" "$tier" "$name" "$(date -Iseconds)" >> runs_q.tsv
