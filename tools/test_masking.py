#!/usr/bin/env python3
"""test_masking.py: planted cases that pin mcheck's masking rules (review 2026-12-22). Each case is a tiny source in
tests/masking/ checked by try.py against a real function of u9.exe; the expected verdict is fixed here.
Run: python tools/test_masking.py        (4 try.py runs, about 15 s each on a quiet machine)
A case that changes its verdict means a masking rule changed: do not post until it is understood."""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = [  # file, function, expected, what it pins
    ("negkey", "T_negkey", "FAIL", "store to the neighbour global; a third row lies the same distance behind it (sym-N coincidence)"),
    ("negkey_ok", "T_negkey_ok", "PASS", "the same store to the right global"),
    ("constval", "T_const", "FAIL", "bss row over a .rdata constant, ours has 2.0f for 1.25f"),
    ("constval_ok", "T_const_ok", "PASS", "the same with the right value"),
    # true sym-N references (arr[i - 1]) are pinned by the full build: mcheck prints "sym-N refs: 5 confirmed"
]
bad = 0
for f, fn, want, what in CASES:
    p = subprocess.run([sys.executable, "tools/try.py", f"tests/masking/{f}.cpp", fn, "--rows", f"tests/masking/{f}.tsv", "--no-equiv", "--quiet",
                        "--note", "test_masking"], cwd=HERE, capture_output=True, text=True)
    m = re.search(rf"^(PASS|FAIL) {fn}\b.*", p.stdout, re.M)
    got = m.group(1) if m else "NO RESULT"
    ok = got == want; bad += not ok
    print(f"{'ok  ' if ok else 'WRONG'} {f}: {got} (expected {want}) - {what}")
    if not ok: print("     " + "\n     ".join((p.stdout + p.stderr).strip().splitlines()[-6:]))
print("test_masking:", "all as expected" if not bad else f"{bad} case(s) changed")
sys.exit(1 if bad else 0)
