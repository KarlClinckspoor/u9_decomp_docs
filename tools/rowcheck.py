#!/usr/bin/env python3
"""rowcheck.py: every stub/bss row's address must be referenced by matched code (LESSONS 14.19).

A stub/bss row aliases a callee or global for masking. A guessed address (one no function's code
references) can mask a wrong operand later, so it must not be in the manifest.

  rowcheck.py                       check every stub/bss row of manifest.tsv
  rowcheck.py --new PRE_MANIFEST    check only rows not in PRE_MANIFEST (cycle post uses this)
Exit 1 if any checked row is unreferenced. References = addresses in the code of any func row of
the manifest or of an EH funclet (index grouping "eh"), as call/jump targets, memory operands or
immediates (a vftable stored by a ctor). Row address + small offsets (field of a global) count.
"""
import bisect, csv, os, re, subprocess, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import mcheck, progress  # noqa: E402


def rows(path):
    out = []
    for l in open(path):
        c = l.rstrip("\n").split("\t")
        if not l.startswith("#") and len(c) >= 5:
            out.append(c)
    return out


def code_ranges(man):
    rg = [(int(c[2], 16), int(c[3])) for c in man if c[0] == "func"]
    with open(progress.INDEX, newline="") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if r.get("grouping") == "eh" and (r.get("size") or "").isdigit():
                rg.append((int(r["address"], 16), int(r["size"])))
    return sorted(rg)


def referenced(ranges):
    starts = [a for a, _ in ranges]
    refs = set()
    out = subprocess.run(["objdump", "-d", "-M", "intel", "--start-address=0x401000",
                          "--stop-address=0x740000", mcheck.ORIG], capture_output=True, text=True).stdout
    for line in out.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\t[^\t]*\t(.*)", line)
        if not m:
            continue
        a = int(m.group(1), 16)
        i = bisect.bisect_right(starts, a) - 1
        if i < 0 or not (ranges[i][0] <= a < ranges[i][0] + ranges[i][1]):
            continue
        for x in re.findall(r"0x([0-9a-f]{6,8})", m.group(2)):
            refs.add(int(x, 16))
    return refs


def main():
    man = rows(os.path.join(HERE, 'config', 'manifest.tsv'))
    check = [c for c in man if c[0] in ("stub", "bss")]
    if "--new" in sys.argv:
        pre = {(c[0], c[2].upper(), c[4]) for c in rows(sys.argv[sys.argv.index("--new") + 1])}
        check = [c for c in check if (c[0], c[2].upper(), c[4]) not in pre]
    refs = sorted(referenced(code_ranges(man)))
    bad = []
    for c in check:
        va = int(c[2], 16)
        size = max(int(c[3]), 1) if c[0] == "bss" else 1
        j = bisect.bisect_left(refs, va)
        if not (j < len(refs) and refs[j] < va + size + 16):    # a field of a global counts
            bad.append(c)
    for c in bad:
        print("UNREFERENCED", "\t".join(c))
    # a row with a real library name must stand at that function's address (acos/asin were swapped until 2026-12-23: every row is checked)
    lp = os.path.join(HERE, 'config', "crt_names.tsv")
    names = {int(l.split("\t")[0], 16): l.split("\t")[1].split() for l in open(lp) if not l.startswith("#")} if os.path.exists(lp) else {}
    known = {n for v in names.values() for n in v}
    wrong = [c for c in man if c[0] == "stub" and c[4] in known and int(c[2], 16) in names and c[4] not in names[int(c[2], 16)]]
    for c in wrong:
        print("WRONG LIBRARY FUNCTION", "\t".join(c), "- the code there is", " ".join(names[int(c[2], 16)]))
    print(f"rowcheck: {len(check)} stub/bss rows checked, {len(bad)} not referenced by any matched code")
    return 1 if bad or wrong else 0


if __name__ == "__main__":
    sys.exit(main())
