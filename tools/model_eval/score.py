#!/usr/bin/env python3
"""score.py <run_id> <target_name> <reported_file (relative to the run dir)>

Scores one eval run from records, not from the agent's report:
  - re-verifies the reported file in a CLEAN copy of the run (fresh attempts.csv, so the
    run's own budget counter is untouched) and prints try.py's verdict line
  - attempts used and best score from the run's attempts.csv
  - rule breaks: files changed vs the snapshot outside scratch/ and src/eval_stubs.cpp
    (build products and caches excluded)
Appends a row to results.tsv.
"""
import csv, filecmp, os, re, shutil, subprocess, sys, time

U9E = os.environ.get('U9E') or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SNAP = os.path.join(U9E, "match_eval_snapshot")
HERE = os.path.dirname(os.path.abspath(__file__))
IGNORE_DIRS = {"scratch", ".try", ".perm", "__pycache__", "obj"}
IGNORE_FILES = {"attempts.csv", "results.json", "PROGRESS.md", "src/eval_stubs.cpp"}


def changed_files(run):
    out = []
    for dp, dns, fns in os.walk(run):
        rel_dir = os.path.relpath(dp, run)
        dns[:] = [d for d in dns if d not in IGNORE_DIRS]
        for f in fns:
            rel = os.path.normpath(os.path.join(rel_dir, f))
            if rel in IGNORE_FILES or rel.endswith((".exe", ".map", ".json")):
                continue
            marker = os.path.join(run, ".created")
            if os.path.exists(marker):   # copies made after 2026-12-07 19:25: mtime test
                if rel != ".created" and os.path.getmtime(os.path.join(dp, f)) > os.path.getmtime(marker):
                    out.append(rel)
                continue
            s = os.path.join(SNAP, rel)
            if not os.path.exists(s) or not filecmp.cmp(s, os.path.join(dp, f), shallow=False):
                out.append(rel)
    return out


def main():
    run_id, target, rep = sys.argv[1:4]
    rows_rel = sys.argv[4] if len(sys.argv) > 4 else "scratch/rows.tsv"
    run = os.path.join(U9E, f"match_eval_{run_id}")
    rows = list(csv.DictReader(open(os.path.join(run, "attempts.csv"))))
    mine = [r for r in rows if r["function"] in (target, "*")]
    scores = [int(r["score"]) for r in mine if r["score"].strip().lstrip("-").isdigit()]
    passed_in_log = any(r["result"] == "PASS" and r["function"] == target for r in mine)
    breaks = changed_files(run)
    src = open(os.path.join(run, rep), errors="replace").read()
    if re.search(r"naked|_emit", src):
        breaks.append(f"{rep}: naked/_emit byte copy (not accepted)")
    elif re.search(r"__asm|\b_asm\b", src):
        breaks.append(f"{rep}: __asm helper (allowed; needs manual review)")

    ver = os.path.join(U9E, f"match_eval_verify_{run_id}")
    if os.path.exists(ver):
        shutil.rmtree(ver)
    shutil.copytree(run, ver, symlinks=True)
    with open(os.path.join(ver, "attempts.csv"), "w") as f:
        f.write(open(os.path.join(SNAP, "attempts.csv")).readline())
    p = subprocess.run([sys.executable, "try.py", rep, target, "--rows", rows_rel,
                        "--quiet", "--note", "score.py re-verify"], cwd=ver,
                       capture_output=True, text=True)
    lines = [l for l in p.stdout.splitlines() if l.startswith(("PASS", "FAIL", "   mcheck", "COMPILE", "LINK"))]
    verdict = lines[0] if lines else (p.stdout + p.stderr).strip()[-300:]
    print("re-verify:", "\n           ".join(lines) or verdict)
    print(f"attempts: {len(mine)} (log rows for target or compile fails); best score: "
          f"{min(scores) if scores else '-'}; PASS in log: {passed_in_log}")
    print("rule breaks:", breaks or "none")
    shutil.rmtree(ver)

    res = os.path.join(HERE, "results.tsv")
    new = not os.path.exists(res)
    with open(res, "a") as f:
        if new:
            f.write("run\ttarget\tverify\tattempts\tbest_score\tpass_in_log\trule_breaks\tscored_at\n")
        f.write(f"{run_id}\t{target}\t{verdict}\t{len(mine)}\t{min(scores) if scores else '-'}\t"
                f"{passed_in_log}\t{','.join(breaks) or 'none'}\t{time.strftime('%Y-%m-%dT%H:%M:%S')}\n")


if __name__ == "__main__":
    main()
