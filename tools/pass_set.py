#!/usr/bin/env python3
"""pass_set.py: the passing set of the last build (results.json), keyed by VA.

  pass_set.py                 print "VA<TAB>kind<TAB>name" for every passing row, sorted by VA
  pass_set.py --out FILE      write that list to FILE
  pass_set.py --diff A B      compare two such files: print LOST and GAINED rows; exit 1 if any LOST
"""
import json, os, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def current():
    names = set(json.load(open(os.path.join(HERE, 'build', 'results.json')))["pass_list"])
    out = {}
    for l in open(os.path.join(HERE, 'config', 'manifest.tsv')):
        if l.startswith("#"):
            continue
        c = l.rstrip("\n").split("\t")
        if len(c) >= 3 and c[1] in names:
            out[c[2].upper()] = (c[0], c[1])
    missing = names - {n for _, n in out.values()}
    if missing:
        raise SystemExit(f"pass_list names without a manifest row: {sorted(missing)[:10]}")
    return out


def load(path):
    out = {}
    for l in open(path):
        va, kind, name = l.rstrip("\n").split("\t")
        out[va] = (kind, name)
    return out


def write(d, path):
    with open(path, "w") as f:
        for va in sorted(d):
            f.write(f"{va}\t{d[va][0]}\t{d[va][1]}\n")


def diff(a, b):
    lost = sorted(set(a) - set(b))
    gained = sorted(set(b) - set(a))
    for va in lost:
        print(f"LOST\t{va}\t{a[va][0]}\t{a[va][1]}")
    for va in gained:
        print(f"GAINED\t{va}\t{b[va][0]}\t{b[va][1]}")
    print(f"{len(a)} -> {len(b)}: lost {len(lost)}, gained {len(gained)}")
    return lost


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--diff"]:
        sys.exit(1 if diff(load(a[1]), load(a[2])) else 0)
    d = current()
    if a[:1] == ["--out"]:
        write(d, a[1])
        print(f"{len(d)} passing rows -> {a[1]}")
    else:
        for va in sorted(d):
            print(f"{va}\t{d[va][0]}\t{d[va][1]}")
