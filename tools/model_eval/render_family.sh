#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# render_family.sh <id> <head_va_hex>  -> prompt_<id>_sonnet.md from prompt_family.md
set -e
HEX=$(printf '%X' 0x$2); LO=$(printf '%08x' 0x$2)
read -r count size _ < <(awk -F'\t' -v h="$HEX" '{split($5,a," "); if (a[1]==h) print $1, $2}' families_full.tsv)
[ -n "$count" ] || { echo "no family with head $HEX"; exit 1; }
RUN=$U9E/match_eval_$1_sonnet
sed -e "s|{NAME}|FUN_$LO|g" -e "s|{VA}|0x$HEX|g" -e "s|{HEX}|$HEX|g" -e "s|{SIZE}|$size|g" \
    -e "s|{COUNT}|$count|g" -e "s|{RUNDIR}|$RUN|g" prompt_family.md > prompt_$1_sonnet.md
echo "prompt_$1_sonnet.md: $count x $size B head $HEX"
