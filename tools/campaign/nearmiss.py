#!/usr/bin/env python3
"""Classify ONE near-miss: what kind of difference separates candidate from original.
(R7.1 of docs/decomp-roadmap.md, 2026-12-09. Classification only: it does NOT prove
equivalence; an acceptance checker would be a separate, stricter step.)

Usage (cwd = a match-like directory, so its diff.py / manifest are used):
  python3 nearmiss.py <func> <cand.exe> [rows.tsv ...]      -> one JSON line on stdout

Groups (first that applies):
  COUNT  instruction counts differ (extra / missing instructions; size may differ)
  INSN   same count, but some instruction differs (or is substituted) in opcode or in a non-register,
         non-stack operand (immediate, addressing form)
  CONST  same instructions; a memory constant is a literal on one side, a named global on the other
  STACK  only register names, positions and/or [esp/ebp+disp] displacements differ
  ORDER  same instructions (modulo registers), some in different positions
  REG    only register names differ
Flags refine it:
  reg_global   one consistent register bijection explains every line (pure renaming)
  reg_abi      that renaming moves eax/ecx/edx/esp/ebp (implicit uses: calls, ret, mul,
               thiscall) -> not safe as a pure renaming
  same_bytes   candidate byte length == original byte length
"""
import collections, json, os, re, sys

sys.path.insert(0, os.getcwd())
import diff  # noqa: E402  (the cwd's diff.py)

FAM = {}
for f, names in {"a": "al ah ax eax", "b": "bl bh bx ebx", "c": "cl ch cx ecx",
                 "d": "dl dh dx edx", "si": "si esi", "di": "di edi", "bp": "bp ebp",
                 "sp": "sp esp"}.items():
    for n in names.split():
        FAM[n] = f
REG = re.compile(r"\b(e?[abcd]x|[abcd][lh]|e?[sd]i|e?[sb]p)\b")
STK = re.compile(r"\[(e?[sb]p)([+-])0x[0-9a-f]+\]")
BR = re.compile(r"\bL\+0x[0-9a-f]+")
JT = re.compile(r"(FUN_[0-9a-fA-F]{8}|\w+_[0-9A-F]{8})\+0x[0-9a-f]+")
CREF = re.compile(r"ds:(<abs>|[A-Za-z_]\w*(\+0x[0-9a-f]+)?)")
NUM = re.compile(r"\b0x[0-9a-f]+\b|\b\d+\b")


def regs(t):
    return [FAM[m] for m in REG.findall(t)]


def stackless(t):
    return STK.sub(lambda m: f"[{m.group(1)}{m.group(2)}D]", t)


def classify(pairs, on, nn, oins, nins):
    tags = collections.Counter(p[0] for p in pairs)
    flags = set()
    # second chance for unmatched lines: same text modulo registers elsewhere = moved+renamed
    only_o = [p for p in pairs if p[0] == "-"]
    only_n = [p for p in pairs if p[0] == "+"]
    used = set()
    moved_r = 0
    for p in only_o:
        k = next((q for q in only_n if id(q) not in used and diff.regless(on[p[1]]) == diff.regless(nn[q[2]])), None)
        if k is not None:
            used.add(id(k)); moved_r += 1
    extra = len(only_n) - moved_r
    missing = len(only_o) - moved_r
    tilde = {"stack": 0, "const": 0, "imm": 0, "operand": 0}
    examples = []
    for tag, i, j in pairs:
        if tag == "~":
            a, b = diff.regless(on[i]), diff.regless(nn[j])
            if stackless(a) == stackless(b):
                tilde["stack"] += 1
            elif CREF.sub("C", a) == CREF.sub("C", b):
                tilde["const"] += 1
            elif NUM.sub("N", a) == NUM.sub("N", b):
                tilde["imm"] += 1
            else:
                tilde["operand"] += 1
        if tag != "=" and len(examples) < 4:
            examples.append(f"{tag} {on[i] if i is not None else '':<34} | {nn[j] if j is not None else ''}")
    # register bijection from '=' and 'r' lines (and stack-only '~' lines)
    fwd, back, consistent = {}, {}, True
    for tag, i, j in pairs:
        if tag in "=rm" or (tag == "~" and stackless(diff.regless(on[i])) == stackless(diff.regless(nn[j]))):
            ro, rn = regs(on[i]), regs(nn[j])
            if len(ro) != len(rn):
                consistent = False; continue
            for x, y in zip(ro, rn):
                if fwd.setdefault(x, y) != y or back.setdefault(y, x) != x:
                    consistent = False
    moved_regs = {x: y for x, y in fwd.items() if x != y}
    if tags["r"] or moved_r:
        flags.add("reg_global" if consistent else "reg_local")
        if consistent and any(x in ("a", "c", "d", "sp", "bp") for x in moved_regs):
            flags.add("reg_abi")
    ob = sum(len(b) for _, b, _ in oins)
    nb = sum(len(b) for _, b, _ in nins)
    if ob == nb:
        flags.add("same_bytes")
    if len(oins) != len(nins):
        group = "COUNT"
    elif tags["x"] or tilde["imm"] or tilde["operand"] or extra or missing:
        group = "INSN"
    elif tilde["const"]:
        group = "CONST"
    elif tilde["stack"]:
        group = "STACK"
    elif tags["m"] or moved_r:
        group = "ORDER"
    elif tags["r"]:
        group = "REG"
    else:
        group = "EXACT"
    extra_m = collections.Counter(diff.mnem(nn[q[2]]) for q in only_n if id(q) not in used)
    miss_m = collections.Counter(diff.mnem(on[p[1]]) for p in only_o)
    return {"group": group, "flags": sorted(flags), "n_orig": len(oins), "n_cand": len(nins),
            "bytes_orig": ob, "bytes_cand": nb, "r": tags["r"], "m": tags["m"] + moved_r,
            "x": tags["x"], "stack": tilde["stack"], "const": tilde["const"], "imm": tilde["imm"], "operand": tilde["operand"],
            "extra": extra, "missing": missing,
            "extra_mnem": dict(extra_m), "missing_mnem": dict(miss_m) if missing else {},
            "reg_map": moved_regs, "examples": examples}


def main():
    func, exe = sys.argv[1], sys.argv[2]
    diff.EXTRA_ROWS.extend(os.path.abspath(r) for r in sys.argv[3:])
    rows = diff.load(exe)
    row = diff.find_row(rows, func)
    if "cand_va" not in row:
        raise SystemExit(f"{row['name']}: candidate symbol not in map")
    import mcheck
    nxt = min((v for v in mcheck.parse_map(exe).values() if v > row["cand_va"]), default=row["cand_va"] + row["size"])
    csize = min(nxt - row["cand_va"], 2 * row["size"] + 64)
    oimg = diff.Image(mcheck.ORIG, rows, cand=False)
    nimg = diff.Image(exe, rows, cand=True)
    oins = diff.strip_pad(mcheck.disasm(mcheck.ORIG, row["va"], row["va"] + row["size"]))
    nins = mcheck.disasm(exe, row["cand_va"], row["cand_va"] + csize)
    # the candidate ends at its int3 padding (VC5 never emits int3 inside a function) unless it is
    # longer than the original's span: then keep up to the original size + the overhang to a ret/jmp
    cut = next((k for k, (_, _, t) in enumerate(nins) if k and re.match(r"(int3|nop|lea esi,\[esi|xchg ax,ax)", t)
                and re.match(r"(ret|jmp)\b", nins[k - 1][2])), len(nins))
    nins = diff.strip_pad(nins[:cut])
    ro, rn = diff.readings(oins, oimg), diff.readings(nins, nimg)
    on = diff.normalise(oins, row["va"], row["size"], oimg, other=rn)
    nn = diff.normalise(nins, row["cand_va"], csize, nimg, other=ro)
    # 2) branch-target and jump-table offsets are consequences of size changes upstream
    on = [JT.sub(r"\1+J", BR.sub("L", t)) for t in on]
    nn = [JT.sub(r"\1+J", BR.sub("L", t)) for t in nn]
    pairs = diff.align(on, nn)
    score = sum(diff.COST[p[0]] for p in pairs)
    out = classify(pairs, on, nn, oins, nins)
    out.update(func=row["name"], va=f"{row['va']:08X}", size=row["size"], score=score)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
