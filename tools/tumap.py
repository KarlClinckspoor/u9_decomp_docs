#!/usr/bin/env python3
"""R2: TU-segmented address map of u9.exe .text, with per-segment flag guesses.

Usage: tumap.py [--stats] [--region LO-HI] [--min-run N] [--out tu_map.tsv]

Signals (roadmap R2):
  - prologue class: F = push ebp; mov ebp,esp (frame pointer, /Og- style);
    N = no frame (/O2 style); E = EH frame (55 8b ec 6a ff 68 …, wildcard:
    EH is per-function, not per-TU); T = trivial (<= 2 B, wildcard)
  - padding bytes between functions: cc vs 90 vs mixed vs none
  - gaps containing non-padding bytes (dead code / patched functions / data)
  - .rdata string-run ordering (corroboration pass)

Output tu_map.tsv: start_va end_va nfuncs flags confidence evidence
Ground truth for calibration: avatar cluster /Og- (LESSONS §5), combat and
process clusters /O2 (manifest PER_FILE_FLAGS + matched sources).
"""
import os, sys, json, struct, collections

# Hand-written-asm rasterizer: never sweep/famgen inside it. Evidence (2026-12-11): every function
# starting at an unaligned address lies in [0x453025, 0x490D70); aligned C++ resumes at 0x490D70
# (FUN_00491d10/491e60/491e90 already byte-match). sweep.sh had 0x48B000, sweep2.sh 0x492000.
RASTERIZER_RANGE = (0x452CB0, 0x490D70)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
U9 = HERE
EXE = os.path.join(U9, "u9.exe")
EXPORT = os.path.join(U9, "reference", "export", "funcs.jsonl")
TEXT_LO, TEXT_HI = 0x401000, 0x73FA3A
CRT_START = 0x7108E0
FILE_DELTA = 0x400C00

B = open(EXE, "rb").read()

# section-aware file offsets (the .text delta 0x400C00 is NOT valid for .rdata)
SECTIONS = [(0x401000, 0x33EA3A, 0x400),      # .text
            (0x740000, 0x3E436, 0x33F000),    # .rdata
            (0x77F000, 0xB8C00, 0x37D600),    # .data
            (0x1336000, 0xD80, 0x436200),     # _ADATA
            (0x1337000, 0xB5C, 0x437000)]     # .rsrc


def off(va):
    for vma, size, fo in SECTIONS:
        if vma <= va < vma + size:
            return fo + (va - vma)
    return va - FILE_DELTA   # fallback (.text)


def rd32(va):
    return struct.unpack_from("<I", B, off(va))[0]


def funcinfo_of(va):
    """EH prologue pushes a .text thunk: mov eax,<funcinfo>; jmp handler.
    Return the .rdata funcinfo VA, or None."""
    b = B[off(va):off(va) + 16]
    i = b.find(b"\x6a\xff\x68")
    if i < 0 or i + 7 > len(b):
        return None
    thunk = struct.unpack_from("<I", b, i + 3)[0]
    if not (TEXT_LO <= thunk < TEXT_LO + 0x33EA3A):
        return None
    tb = B[off(thunk):off(thunk) + 5]
    if tb[0] != 0xB8:
        return None
    return struct.unpack_from("<I", tb, 1)[0]


def load_funcs():
    """Real game functions (no thunks/funclets), address order."""
    out = []
    with open(EXPORT) as f:
        for line in f:
            r = json.loads(line)
            if r.get("thunk"):
                continue
            nm = r["name"]
            if nm.startswith(("Unwind@", "ehunwind_", "ehhandler_", "Catch@")):
                continue
            va = int(r["addr"], 16)
            if va >= CRT_START:
                continue
            out.append(dict(va=va, size=int(r["size"]), name=nm,
                            ns=r.get("ns") or "", eh="ExceptionList" in (r.get("c") or ""),
                            callers=len(r.get("callers") or [])))
    import fnindex
    out = fnindex.index_apply(out, keep_missing=True)   # index = sizes/boundaries
    out.sort(key=lambda r: r["va"])
    return out


def prologue(va, size):
    b = B[off(va):off(va) + min(size, 8)]
    if size <= 2:
        return "T"
    if b[:3] == b"\x55\x8b\xec":
        if b[3:6] == b"\x6a\xff\x68":
            return "E"
        return "F"
    # EH without ebp? VC5 /O2 EH still sets up ebp; check fs:[0] pattern anyway
    if b[:2] == b"\x6a\xff":
        return "E"
    return "N"


def padding(end_va, next_va):
    """end_va = last byte of function (inclusive). Returns (kind, nbytes, junk).

    kind is the LEADING run of cc/90 only: gaps may continue with missed
    functions or switch jump tables (junk), which do not change the padding
    style the compiler emitted for this function.
    """
    if next_va <= end_va + 1:
        return "none", 0, False
    pad = B[off(end_va + 1):off(next_va)]
    junk = any(x not in (0xCC, 0x90) for x in pad)
    c = pad[0]
    if c in (0xCC, 0x90):
        n = 0
        while n < len(pad) and pad[n] == c:
            n += 1
        return ("cc" if c == 0xCC else "90"), n, junk
    return "none", 0, junk


def features(funcs):
    for i, f in enumerate(funcs):
        f["pro"] = prologue(f["va"], f["size"])
        nxt = funcs[i + 1]["va"] if i + 1 < len(funcs) else f["va"] + f["size"]
        f["pad"], f["padn"], f["junk"] = padding(f["va"] + f["size"] - 1, nxt)
        f["gap"] = nxt - (f["va"] + f["size"])
        f["fi"] = funcinfo_of(f["va"]) if f["eh"] else None
    return funcs


def vote(f):
    """+ = /Og- evidence, - = /O2 evidence, 0 = neutral. |2| = strong."""
    pro, pad = f["pro"], f["pad"]
    if pro == "F" and pad == "cc":
        return 2
    if pro in ("N", "E", "T") and pad == "90":
        return -2
    if pro == "E" and pad == "cc":
        return 1
    if pro == "F" and pad == "90":
        return -1
    if pro == "F":
        return 1
    if pro == "N":
        return -1
    return 0


def segment(funcs):
    """Greedy change-point segmentation on the vote sequence.

    A strong opposing vote closes the current region; a weak opposing vote
    only closes it when the next non-neutral vote agrees (hysteresis).
    Neutral functions attach to the current region.
    """
    regions = []
    cur = None
    for i, f in enumerate(funcs):
        v = vote(f)
        if cur is None:
            cur = dict(start=i, mode=(1 if v > 0 else -1 if v < 0 else 0), votes=[])
        if v == 0 or cur["mode"] == 0 or (v > 0) == (cur["mode"] > 0):
            if cur["mode"] == 0 and v != 0:
                cur["mode"] = 1 if v > 0 else -1
            cur["votes"].append(v)
            continue
        # opposing vote
        if abs(v) == 1:
            nxt = next((vote(funcs[j]) for j in range(i + 1, len(funcs))
                        if vote(funcs[j]) != 0), 0)
            if nxt == 0 or (nxt > 0) == (cur["mode"] > 0):
                cur["votes"].append(v)   # absorb weak anomaly
                continue
        cur["end"] = i
        regions.append(cur)
        cur = dict(start=i, mode=1 if v > 0 else -1, votes=[v])
    if cur:
        cur["end"] = len(funcs)
        regions.append(cur)
    return regions


def confidence(reg, funcs):
    votes = reg["votes"]
    strong = sum(1 for v in votes if abs(v) == 2)
    n = len(votes)
    agree = sum(1 for v in votes if v != 0 and (v > 0) == (reg["mode"] > 0))
    nonneutral = sum(1 for v in votes if v != 0)
    frac = agree / nonneutral if nonneutral else 0
    if n >= 3 and strong >= 2 and frac >= 0.8:
        return "high"
    if n >= 2 and frac >= 0.6:
        return "med"
    return "low"


def cmd_stats(funcs):
    print(f"game functions: {len(funcs)}  (export, < 0x{CRT_START:X}, no thunks/funclets)")
    print("prologue classes:", dict(collections.Counter(f["pro"] for f in funcs)))
    print("padding kinds:  ", dict(collections.Counter(f["pad"] for f in funcs)))
    print("junk gaps:      ", sum(1 for f in funcs if f["junk"]))
    x = collections.Counter((f["pro"], f["pad"]) for f in funcs)
    print("prologue x padding:")
    for (pro, pad), n in sorted(x.items()):
        print(f"  {pro} {pad:4} {n}")
    print("\ncalibration regions:")
    for lo, hi, tag in [(0x413C00, 0x414500, "combat (/O2)"),
                        (0x449E00, 0x44A100, "combat mult (/O2)"),
                        (0x49D800, 0x49E300, "avatar (/Og- cluster)"),
                        (0x5DD600, 0x5DDD00, "process reg (/O2)")]:
        print(f"--- {tag} {lo:X}-{hi:X}")
        for f in funcs:
            if lo <= f["va"] < hi:
                print(f"  {f['va']:08X} {f['size']:5d} {f['pro']} pad={f['pad']:4}"
                      f"({f['padn']:2d}) {'JUNK' if f['junk'] else ''} {f['name']}")


def split_by_funcinfo(regions, funcs, gap_min=0x40):
    """Sub-split flag-homogeneous regions at large gaps between consecutive EH
    funcinfos. u9's funcinfo table (.rdata, magic 0x19930520) is TU-ordered and
    globally monotonic; within a TU consecutive EH funcinfos sit ~0x28-0x40 apart
    (the struct + alignment). A gap > gap_min means intervening .rdata (a TU's
    strings/vtables/floats, or the tail of one TU before the next) -> a CANDIDATE
    object boundary, medium confidence. EH-free stretches give no signal and stay
    merged. NOTE: u9 game string literals are in .data (NOT TU-ordered), so the
    roadmap's .rdata-string-run signal does not apply here; funcinfo is the
    densest reliable TU-order signal (2375 verified EH functions)."""
    out = []
    for reg in regions:
        fs = funcs[reg["start"]:reg["end"]]
        pconf = confidence(reg, funcs)   # flag-assignment confidence (parent)
        eh = [(k, f["fi"]) for k, f in enumerate(fs) if f.get("fi")]
        cuts = []
        for j in range(1, len(eh)):
            (k0, fi0), (k1, fi1) = eh[j - 1], eh[j]
            if fi1 - fi0 > gap_min:
                cuts.append(k1)
        start = 0
        for c in cuts + [len(fs)]:
            if c > start:
                out.append(dict(start=reg["start"] + start, end=reg["start"] + c,
                                mode=reg["mode"], votes=reg["votes"][start:c],
                                pconf=pconf,
                                split="fi" if (start or c < len(fs)) else ""))
            start = c
    return out


def cmd_map(funcs, out_path, gap_min=0x40):
    flag_regions = segment(funcs)
    n0 = len(flag_regions)
    regions = split_by_funcinfo(flag_regions, funcs, gap_min)
    rows = []
    for reg in regions:
        fs = funcs[reg["start"]:reg["end"]]
        conf = reg.get("pconf") or confidence(reg, funcs)   # flag confidence
        flags = "/Og-" if reg["mode"] > 0 else "/O2" if reg["mode"] < 0 else "?"
        strong = sum(1 for v in reg["votes"] if abs(v) == 2)
        junk = sum(1 for f in fs if f["junk"])
        fis = [f["fi"] for f in fs if f.get("fi")]
        fi_range = f"{min(fis):X}-{max(fis):X}" if fis else "-"
        ev = f"strong={strong}/{len(fs)}"
        if junk:
            ev += f" junk={junk}"
        if reg.get("split"):
            ev += " fi-gap(candidate-obj-boundary)"
        rows.append((fs[0]["va"], fs[-1]["va"] + fs[-1]["size"], len(fs),
                     flags, conf, fi_range, ev))
    with open(out_path, "w") as f:
        f.write("# TU map (GENERATED by tumap.py). Flag-homogeneous regions split at\n"
                "# candidate object boundaries (funcinfo gap > %#x). NOT exact objs:\n"
                "# EH-free stretches stay merged; u9 game strings are in .data (not\n"
                "# TU-ordered) so the .rdata-string signal is unavailable. funcinfo\n"
                "# (.rdata magic 0x19930520) is the dense TU-order signal.\n" % gap_min)
        f.write("start_va\tend_va\tnfuncs\tflags\tconfidence\tfuncinfo_range\tevidence\n")
        for lo, hi, n, flags, conf, fir, ev in rows:
            f.write(f"{lo:08X}\t{hi:08X}\t{n}\t{flags}\t{conf}\t{fir}\t{ev}\n")
    modes = collections.Counter(r[3] for r in rows)
    confs = collections.Counter(r[4] for r in rows)
    sizes = sorted(r[2] for r in rows)
    print(f"regions: {n0} flag-homogeneous, {len(rows)} after funcinfo-gap split (>{gap_min:#x})")
    print("flags:", dict(modes), " confidence:", dict(confs))
    print(f"funcs/region: min {sizes[0]} med {sizes[len(sizes)//2]} max {sizes[-1]}")
    print("target (Rich unmarked objects): 1117 incl. CRT/libs; EH-free TUs unsplit")
    print("\ncalibration (known /O2 vs /Og- switches):")
    ok = True
    for lo, hi, tag, want in [(0x413C00, 0x414500, "combat", "/O2"),
                              (0x449E00, 0x44A100, "combat mult", "/O2"),
                              (0x49D800, 0x49E300, "avatar", "/Og-"),
                              (0x5DD600, 0x5DDD00, "process reg", "/O2")]:
        hit = [r for r in rows if r[0] < hi and r[1] > lo]
        good = all(r[3] == want for r in hit)
        ok &= good
        print(f"  [{'OK' if good else 'XX'}] {tag:12} want {want}: " +
              ", ".join(f"{r[0]:X}-{r[1]:X} {r[3]} ({r[4]}, {r[2]}f)" for r in hit))
    print(f"\ncalibration {'PASS' if ok else 'FAIL'}; wrote {out_path}")
    return 0 if ok else 1


def main():
    funcs = features(load_funcs())
    if "--stats" in sys.argv:
        cmd_stats(funcs)
        return 0
    if "--region" in sys.argv:
        lo, hi = (int(x, 16) for x in sys.argv[sys.argv.index("--region") + 1].split("-"))
        for f in funcs:
            if lo <= f["va"] < hi:
                print(f"{f['va']:08X} {f['size']:5d} {f['pro']} pad={f['pad']:4}"
                      f"({f['padn']:2d}) {'JUNK' if f['junk'] else ''} {f['name']}")
        return 0
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv \
        else os.path.join(HERE, "config", "tu_map.tsv")
    gap = int(sys.argv[sys.argv.index("--gap") + 1], 0) if "--gap" in sys.argv else 0x40
    return cmd_map(funcs, out, gap)


if __name__ == "__main__":
    sys.exit(main())
