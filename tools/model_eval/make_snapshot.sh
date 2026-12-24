#!/bin/bash
U9E="${U9E:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/.venv/bin:$PATH"  # repo uv venv
# Freeze match/ once into ../match_eval_snapshot (the starting state of every run).
set -e
[ -e "$U9E/match_eval_snapshot" ] && { echo "snapshot exists; refusing to overwrite"; exit 1; }
cp -a "$U9E/match" "$U9E/match_eval_snapshot"
cd "$U9E/match_eval_snapshot"
# keep the compiled objects (and the disassembly cache) so a run's first try.py takes seconds, not minutes
find .try -mindepth 1 -maxdepth 1 ! -name obj ! -name orig_disasm.pickle -exec rm -rf {} + 2>/dev/null || true
for o in .try/obj/*.obj; do [ -e "src/$(basename "$o" .obj).cpp" ] || rm -f "$o"; done
rm -rf .perm __pycache__ build.py.bak-* candidate.exe candidate.map placed_u9.exe crt_test.exe crt_test.map
find scratch -mindepth 1 -delete
[ -e src/eval_stubs.cpp ] || : > src/eval_stubs.cpp   # workers expect it; starts empty
head -1 attempts.csv > attempts.csv.new && mv attempts.csv.new attempts.csv
# budget: try.py reads <run>/BUDGET (default 8) and refuses the run after it (a run = distinct time+file; famgen runs excluded)
python3 - <<'PY'
s = open('try.py').read()
s = s.replace("def main():\n", "def main():\n    _fam = '--note' in sys.argv and sys.argv[sys.argv.index('--note') + 1].startswith('famgen from')\n    if _fam and os.environ.get('U9_FAMGEN') != str(os.getppid()):\n        sys.argv[sys.argv.index('--note') + 1] = 'claimed ' + sys.argv[sys.argv.index('--note') + 1]\n        _fam = False\n    if _fam:\n        pass\n    else:\n        _bf = os.path.join(HERE, 'BUDGET'); _B = int(open(_bf).read()) if os.path.exists(_bf) else 8\n        _n = len({(r['time'], r['file']) for r in csv.DictReader(open(LOG)) if not r['note'].startswith('famgen from')}) if os.path.exists(LOG) else 0\n        if _n >= _B:\n            print(f'BUDGET EXHAUSTED: {_B} try.py runs used in this run (famgen runs do not count). Report your best result.')\n            return 3\n        print(f'  try.py run {_n + 1} of {_B} (budget; count this, not your own tally)')\n", 1)
open('try.py', 'w').write(s)
PY
python3 "$U9E/model_eval/budget_runs.py" try.py   # one file version = one run, however many functions it checks
# these write to the real repo / are not part of a run
for f in build.py progress.py; do printf 'raise SystemExit("disabled in eval runs")\n' > $f; done
echo "snapshot ready"
