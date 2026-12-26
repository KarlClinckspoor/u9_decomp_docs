#!/usr/bin/env python3
"""vermanifest.py OLD NEW [-v]     (118 119)  write config/versions/OLD/manifest.tsv and functions.tsv from those of NEW.

Every row of NEW gets the address its symbol has in OLD. Sources, in this order:
  1. object   the relocations of our own objects. A function that is the same in both programs has symbol + addend at the same places in both;
              the old program's bytes there give the symbol's old address. Functions that only match in OLD because of an `#if U9_VER` are read
              too (build/OLD/obj), so the table gets better while the changed functions are worked on.
  2. pair     the function pairs of config/versions/OLD-NEW.tsv (compare.py)
  3. between  no reader matches yet: the next known addresses before and behind are shifted by the same amount. Functions that the pairs do not
              know (not in the debug table) are taken from 1 or 3 only when our object has the same bytes there
  5. text     a string that stands exactly once between its neighbours in OLD
  4. aligned  only changed functions use it: both programs' code laid side by side (majority). A guess until the function matches; then 1 overrules it
Two functions that give one symbol different addresses are an ERROR (listed, exit 1), never averaged. Rows without any source are left out and
listed in config/versions/OLD/unplaced.tsv. extra.tsv there holds rows made by hand: they win over all of this, and hold the functions that exist only in OLD;
a row with kind `drop` removes a symbol. Needs build/obj and build/candidate.exe of NEW (make build)."""
import bisect, collections, csv, os, re, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "tools"))
import objrel, ver
from mcheck import load_manifest, parse_map, sections, va_to_off

old, new = sys.argv[1:3]; verbose = "-v" in sys.argv
base = lambda v: os.path.join(ROOT, "config") if v == ver.BASE else os.path.join(ROOT, "config", "versions", v)
bdir = lambda v: os.path.join(ROOT, "build", *([] if v == ver.BASE else [v]))
OUT = base(old); os.makedirs(OUT, exist_ok=True)
class Exe:
    def __init__(s, p): s.d = open(p, "rb").read(); s.secs = sections(p)
    def at(s, a, n): o = va_to_off(s.secs, a); return s.d[o:o + n] if o is not None else b""
E, G = Exe(ver.ORIGS[old]), Exe(ver.ORIGS[new])
rows = load_manifest(os.path.join(base(new), "manifest.tsv"))
extra = load_manifest(os.path.join(OUT, "extra.tsv")) if os.path.exists(os.path.join(OUT, "extra.tsv")) else []
hand = {r["cand"]: r for r in extra}
P = list(csv.DictReader(open(os.path.join(ROOT, "config", "versions", f"{old}-{new}.tsv")), delimiter="\t"))
pair = {int(p["new"], 16): (int(p["old"], 16), int(p["old_size"]), "code" if p["old_size"] != p["new_size"] and p["kind"] != "code" else p["kind"]) for p in P if p["new"] and p["old"]}
rowsym = {}
for r in rows: rowsym.setdefault(r["cand"], r)
sym_of = lambda s: rowsym.get(s) or (rowsym.get(s[1:]) if s.startswith("_") else None)

votes = collections.defaultdict(collections.Counter); who = {}          # row address in NEW -> old address: count
byva = {}
for r in rows: byva.setdefault(r["va"], r)
def read(exe, sym, va, size, img, nva=0):
    """votes of one function whose object agrees with img at va in all bytes outside relocations"""
    w = objrel.where(exe).get(sym) or objrel.where(exe).get("_" + sym)
    if not w: return False
    sym = sym if sym in objrel.where(exe) else "_" + sym
    fl = objrel.fields_at(exe, sym, 0, size); path = objrel._find_obj(exe, w[1])
    if fl is None or not path: return False
    _, secs, defs = objrel._load(path); s, v = defs[sym]; a, b = bytearray(secs[s - 1][0][v:v + size]), bytearray(img.at(va, size))
    if len(a) != size or len(b) != size: return False
    raw = bytes(b)
    for k, *_ in fl:
        if k + 4 > size: return False
        a[k:k + 4] = b[k:k + 4] = b"\0" * 4
    if a != b: return False
    for k, name, add, ty in fl:
        r = sym_of(name)
        if not r and nva and ty == 6 and name.lstrip("_").startswith(("$SG", "$T", "??_C@", "real@")):     # no name in the map: the row at the address NEW has here
            r = byva.get((struct.unpack("<I", G.at(nva + k, 4))[0] - add) & 0xFFFFFFFF)
        if not r: continue
        f = struct.unpack_from("<I", raw, k)[0]
        got = (f - add if ty == 6 else va + k + 4 + f - add) & 0xFFFFFFFF
        votes[r["va"]][got] += 1; who.setdefault((r["va"], got), (sym, va + k))
    return True

oldexe = os.path.join(bdir(old), "candidate.exe"); newexe = os.path.join(bdir(new), "candidate.exe")
nread = nchanged = 0; hfun = {r["cand"]: r for r in extra if r["kind"] == "func"}
for r in rows:
    if r["kind"] != "func" or r["cand"].startswith(("static:", "_$E")): continue
    q = pair.get(r["va"])
    if q and read(newexe, r["cand"], q[0], r["size"], E, r["va"]): nread += 1; continue
    h = hfun.get(r["cand"]); va, size = (h["va"], h["size"]) if h else (q[0], q[1]) if q else (0, 0)
    if va and os.path.exists(oldexe) and read(oldexe, r["cand"], va, size, E): nchanged += 1
for h in hfun.values():
    if h["cand"] not in rowsym and os.path.exists(oldexe): nchanged += read(oldexe, h["cand"], h["va"], h["size"], E)

text = next(x for x in G.secs if x[0] == ".text"); tend = text[2] + text[1]
def settle(say):
    """addresses from the votes and the pairs; returns the number of contradictions"""
    global place, src, known
    bad = 0; place = {}; src = {}
    for va, c in votes.items():
        if len(c) > 1:
            settled = any(r["cand"] in hand and hand[r["cand"]]["va"] in c for r in rows if r["va"] == va)      # one symbol of NEW, two in OLD
            bad += not settled
            if say: print(f"{'settled by hand' if settled else 'ERROR'} {va:X}: " + "; ".join(f"{a:X} x{n} (e.g. {who[va, a][0][:50]} @{who[va, a][1]:X})" for a, n in c.most_common(3)))
        place[va] = c.most_common(1)[0][0]; src[va] = "object"
    for va, (o, _, k) in pair.items():
        if va in place and place[va] != o:
            bad += 1
            if say: print(f"ERROR function {va:X}: paired with {o:X}, but callers name {place[va]:X}")
        place.setdefault(va, o); src.setdefault(va, "pair")
    known = sorted(place)
    return bad
settle(False)
def between(va):
    i = bisect.bisect_right(known, va)
    if not 0 < i < len(known): return None
    a, b = known[i - 1], known[i]
    return va + place[a] - a if place[a] - a == place[b] - b and (va >= tend) == (a >= tend) == (b >= tend) else None

# functions the pairs do not know: found by a caller or between their neighbours; what they name counts too
found = {}
for _ in range(2):
    for r in rows:
        if r["kind"] != "func" or r["va"] in pair or r["cand"] in found or not r["size"]: continue
        for o, how in ((place.get(r["va"]), "object"), (between(r["va"]), "between")):
            if o and read(newexe, r["cand"], o, r["size"], E, r["va"]): found[r["cand"]] = (o, how); break
    settle(False)
bad = settle(True)

def code_size(va, size):
    """size of a function without the jump tables behind it (as the rows of NEW have it)"""
    b = E.at(va, size); t = [struct.unpack_from("<I", b, m.start() + 3)[0] - va for m in re.finditer(rb"\xff\x24[\x85\x8d\x95\x9d\xb5\xbd]", b) if m.start() + 7 <= size]
    t = [x for x in t if 0 < x < size]
    if not t: return size
    b = b[:min(t)]
    while True:
        for pad in (b"\x90", b"\x8b\xff", b"\x8d\x49\x00", b"\x8b\xc0"):
            if b.endswith(pad): b = b[:-len(pad)]; break
        else: return len(b)

def aligned():
    """changed functions: addresses in instructions that correspond"""
    import capstone, difflib
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); V = collections.defaultdict(collections.Counter); A = re.compile(r"0x([4-9a-f][0-9a-f]{5}|1[0-3][0-9a-f]{5})\b")
    for p in P:
        if p["kind"] not in ("code", "order", "numbers"): continue
        L = []
        for x, a, n in ((G, p["new"], p["new_size"]), (E, p["old"], p["old_size"])):
            t = [f"{i.mnemonic} {i.op_str}" for i in md.disasm(x.at(int(a, 16), int(n)), int(a, 16))]
            L.append((t, [A.sub("A", y) if y[0] != "j" else y.split()[0] for y in t]))
        for op, i, j, k, l in difflib.SequenceMatcher(None, L[0][1], L[1][1], autojunk=False).get_opcodes():
            if op == "delete" or op == "insert" or j - i != l - k: continue
            for x, y in zip(L[0][0][i:j], L[1][0][k:l]):
                u, v = A.findall(x), A.findall(y)
                if x.split()[0] == y.split()[0] and len(u) == len(v):
                    for g, h in zip(u, v): V[int(g, 16)][int(h, 16)] += 1
    return {a: c.most_common(1)[0][0] for a, c in V.items()}
AL = aligned()

def text_at(va):
    """the string at va in NEW, looked for between the known neighbours in OLD"""
    b = G.at(va, 512); b = b[:b.find(b"\0") + 1]; i = bisect.bisect_right(known, va)
    if len(b) < 3 or not 0 < i < len(known): return None
    lo, hi = place[known[i - 1]], place[known[i]]; d = E.at(lo, max(0, hi - lo) + 1) if hi > lo else b""
    k = d.find(b)
    while k > 0 and d[k - 1]: k = d.find(b, k + 1)             # the tail of a longer string is not it
    return lo + k if k >= 0 and d.count(b"\0" + b) <= 1 else None

out, missing, cnt = [], [], collections.Counter(); used = {}
for r in rows:
    if r["cand"] in hand: continue
    va, size = r["va"], r["size"]
    if r["kind"] == "func":
        q = pair.get(va)
        if not q:
            if r["cand"] not in found: missing.append((r, "not found in " + old)); continue
            o, how = found[r["cand"]]
            cnt["func", how] += 1; out.append(("func", r["name"], o, size, r["cand"])); continue
        o, size, how = q[0], (code_size(q[0], q[1]) if q[2] == "code" else size), "pair"
    elif va in place: o, how = place[va], src[va]
    else: o, how = between(va), "between"
    if o is None: o, how = AL.get(va), "aligned"
    if o is None: o, how = text_at(va), "text"
    if o is None: missing.append((r, "no reader")); continue
    cnt[r["kind"], how] += 1; out.append((r["kind"], r["name"], o, size, r["cand"]))
hva = {r["va"] for r in extra if r["kind"] == "func"}                  # a function row by hand replaces the derived one at its address
out = [r for r in out if not (r[0] == "func" and r[2] in hva)]
out += [(r["kind"], r["name"], r["va"], r["size"], r["cand"]) for r in extra if r["kind"] != "drop"]
with open(os.path.join(OUT, "manifest.tsv"), "w") as f:
    f.write(f"# GENERATED by tools/vermanifest.py {old} {new}: do not edit; rows by hand go into extra.tsv\n# kind\torig_name\torig_va\tsize\tcand_sym\n")
    for k, n, a, s, c in out: f.write(f"{k}\t{n}\t{a:08X}\t{s}\t{c}\n")
with open(os.path.join(OUT, "unplaced.tsv"), "w") as f:
    f.write(f"# GENERATED: rows of {new} without a place in {old}\n")
    for r, why in missing: f.write(f"{why}\t{r['kind']}\t{r['name']}\t{r['va']:08X}\t{r['size']}\t{r['cand']}\n")
with open(os.path.join(OUT, "functions.tsv"), "w") as f:
    f.write("address\tend\tsize\tname\tkind\tnew\n")
    for p in P:
        if p["old"]: a, s = int(p["old"], 16), int(p["old_size"]); f.write(f"{a:08X}\t{a + s - 1:08X}\t{s}\t{p['name'] or 'FUN_%08x' % a}\t{p['kind']}\t{p['new']}\n")
print(f"{nread} functions of {new} and {nchanged} changed ones read; rows: " + ", ".join(f"{k} {h} {n}" for (k, h), n in sorted(cnt.items()))
      + f"; {len(extra)} by hand; {len(missing)} without a place: " + ", ".join(f"{w} {k} {n}" for (w, k), n in sorted(collections.Counter((w, r['kind']) for r, w in missing).items())) + f"; {bad} contradictions")
sys.exit(1 if bad else 0)
