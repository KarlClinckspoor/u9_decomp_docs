#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# render.sh <id> <model>  -> prompt_<id>_<model>.md from prompt.md + targets.tsv
set -e
read -r id tier va size name why < <(awk -F'\t' -v id="$1" '$1==id' targets.tsv | tr '\t' ' ')
RUN=$U9E/match_eval_$1_$2
sed -e "s|{NAME}|$name|g" -e "s|{VA}|$va|g" -e "s|{SIZE}|$size|g" -e "s|{RUNDIR}|$RUN|g" prompt.md > prompt_$1_$2.md
