#!/usr/bin/env python3
"""auto_twin.py [HEAD ...] [--promote]: match the unmatched twins listed in twins.tsv from their head's source (no worker).
Run twins.py first. Reads the differences between head and twin from the original bytes and applies them to a copy of the
head's class + method (class renamed K<twin VA>): called functions / strings / vftables that differ get a renamed
declaration and their own row; immediates and float literals that differ are replaced in the method body. Twins whose FIELD
OFFSETS differ are reported as `layout` and left alone. --promote writes src/tw3_<va>.cpp + rows (run build.py after)."""
import itertools, os, re, struct, subprocess, sys
ME = os.path.dirname(os.path.abspath(__file__)); M = os.path.join(os.path.dirname(ME), "match")
os.chdir(M); sys.path.insert(0, M)
import eh, famgen, mcheck
img = eh.Image(mcheck.ORIG); OUT = "scratch/tw3"; os.makedirs(OUT, exist_ok=True)
man = [l.rstrip("\n").split("\t") for l in open("manifest.tsv") if l.count("\t") >= 4]
by_va = {}
man = [r for r in man if re.fullmatch(r"[0-9A-Fa-f]{6,8}", r[2])]
for r in man: by_va.setdefault(int(r[2], 16), []).append(r)
srcs = {f: open(f, errors="replace").read() for f in sorted(os.listdir("src")) for f in ["src/" + f] if f.endswith(".cpp")}
NUM = re.compile(r"(?<![\w.])(0x[0-9a-fA-F]+|\d+\.\d*(?:e-?\d+)?f?|\d+)(?![\w.])")


def template(head, frow):
    """-> (class, method, text before the body, body) of the head's matched source."""
    sym = frow[4]
    m = re.match(r"\?\?([01])(\w+)@@", sym) or re.match(r"\?()(\w+)@@", sym)
    if m and m[1] in ("0", "1"): cls, meth = m[2], ("~" if m[1] == "1" else "") + m[2]
    else:
        m = re.match(r"\?(\w+)@(\w+)@@", sym)
        if not m: return None
        meth, cls = m[1], m[2]
    pat = re.compile(r"^[^\n;{}]*\b" + cls + "::" + re.escape(meth) + r"\([^)]*\)[^{;]*\{", re.M)
    for f, t in srcs.items():
        if "cls_stubs_" in f: continue
        b = pat.search(t)
        if b: break
    else: return None
    j, d = b.end(), 1
    while d: d += {"{": 1, "}": -1}.get(t[j], 0); j += 1
    pre = t[:b.start()]
    # other method bodies of the same file are dropped, declarations and inline helpers stay
    for x in reversed(list(re.finditer(r"^[^\n;{}]*\b\w+::~?\w+\([^)]*\)[^{;]*\{", pre, re.M))):
        k, d = x.end(), 1
        while d: d += {"{": 1, "}": -1}.get(pre[k], 0); k += 1
        pre = pre[:x.start()] + pre[k:]

    def inc(mm):
        p = "include/cls/" + mm[1]
        return re.sub(r'#include "(?!cls/)(\w+\.h)"', r'#include "cls/\1"', open(p).read()).replace("#pragma once", "") if mm[1] == cls + ".h" and os.path.exists(p) else mm[0]
    return cls, meth, re.sub(r'^\s*#\s*include\s+"cls/([^"]+)".*$', inc, pre, flags=re.M), t[b.start():j]


def lit(tok):
    if re.match(r"0x", tok): return int(tok, 16) & 0xffffffff
    if re.fullmatch(r"\d+", tok): return int(tok)
    return struct.unpack("<I", struct.pack("<f", float(tok.rstrip("f"))))[0]


def fnum(u): return repr(struct.unpack("<f", struct.pack("<I", u))[0]) + "f"


def make(head, size, tw, frow):
    T = template(head, frow)
    if not T: return "no source", []
    cls, meth, pre, body = T; K = f"K{tw:X}"
    hr, tr = famgen.refs(img, head, size), famgen.refs(img, tw, size)
    if size < 40:       # too small for a /GX frame: eh.py found a neighbour's funclets
        hr, tr = ({k: v for k, v in q.items() if isinstance(k, int)} for q in (hr, tr))
    if set(hr) != set(tr): return "operand sets differ", []
    ren, rows, flits = {}, [], []
    for k in sorted(hr, key=str):
        if hr[k] == tr[k]: continue
        hit = False
        for r in by_va.get(hr[k], []):
            ids = [i for i in re.findall(r"[A-Za-z_]\w*", r[4]) if i != cls]
            if r[4].startswith("??_7" + cls + "@@"):
                hit = True; rows.append(("bss", f"vft_{K}", f"{tr[k]:08X}", "4", f"??_7{K}@@6B@")); continue
            c = re.match(r"\?\?[01](\w+)@@", r[4]) or re.match(r"\?(\w+)@", r[4]) or re.match(r"[_@](\w+?)(?:@\d+)?$", r[4])
            n = c and c[1]
            if not n or n == cls or not re.search(r"\b" + re.escape(n) + r"\b", pre + body): continue
            owner = re.match(r"\?\w+@(\w+)@@", r[4])
            if owner and owner[1] != cls and not re.search(r"\b" + owner[1] + r"\b", pre): continue
            if owner and owner[1] == cls and n == meth: continue
            hit = True; ren[n] = f"{n}_{tw:X}"
        if not hit:
            raw = [struct.unpack("<I", img.data[img.off(v):img.off(v) + 4])[0] if img.off(v) else 0 for v in (hr[k], tr[k])]
            if isinstance(k, int) and 0x740000 <= hr[k] < 0x780000: flits.append((k, raw[0], raw[1]))
            else: return f"no name for {hr[k]:#x} -> {tr[k]:#x} at {famgen.keyname(k)}", []
    for k in hr:                # same vftable in head and twin (two ctors of one class): the renamed class needs its own row
        for q in by_va.get(hr[k], []):
            if hr[k] == tr[k] and q[4].startswith("??_7" + cls + "@@"): rows.append(("bss", f"vft_{K}", f"{tr[k]:08X}", "4", f"??_7{K}@@6B@"))
    # every row of a renamed identifier or of the class itself, for addresses the twin references
    inv = {}
    for k in hr: inv.setdefault(hr[k], set()).add(tr[k])
    for va, new in inv.items():
        for r in by_va.get(va, []):
            s = r[4]
            for a, b in list(ren.items()) + [(cls, K)]: s = re.sub(r"(?<![A-Za-z0-9])_?" + a + r"(?=@|$)", lambda q: q[0].replace(a, b), s) if not s.startswith("??") else re.sub(r"(?<=\?\?[01])" + a + r"(?=@@)|(?<=[@UV])" + a + r"(?=@)", b, s)
            if s != r[4]:
                if len(new) > 1: return f"{r[1]}: one name, several targets", []
                rows.append(("stub" if r[0] == "func" else r[0], f"{r[1]}_{tw:X}", f"{min(new):08X}", "0" if r[0] == "func" else r[3], s))
    for a, b in ren.items():
        pre = re.sub(r"\b" + re.escape(a) + r"\b", b, pre); body = re.sub(r"\b" + re.escape(a) + r"\b", b, body)
    defs = ""
    for b in ren.values():      # renamed data must be defined here (nothing else in src/ has the new name)
        m = re.search(r"^[ \t]*extern\s+(\"C\"\s+)?([^;()]*\b" + b + r"\b[^;()]*);", pre, re.M)
        if not m: continue
        c, d = m[1] or "", m[2].split("=")[0].strip()
        if "," in d:            # `extern T a[], b[];`: define only the renamed one
            it = next(x for x in d.split(",") if re.search(r"\b" + b + r"\b", x)).strip()
            d = it if d.startswith(it) else re.match(r"(?:(?:const|unsigned|signed|struct)\s+)*\w+", d)[0] + " " + it
        if re.search(r"\bconst\b", d) and "*" not in d:
            new = f"extern {c}{d.replace('[]', '[4]')} = {{0}};"
        else:
            d = d.replace("[]", "[4]"); new = f'extern "C" {{ {d}; }}' if c else d + ";"
        if new not in defs: defs += new + "\n"       # `extern T a, b;` names two
    # strings the head's file defines itself are already in src/: declare them only
    pre = re.sub(r'^([ \t]*extern\s+"C"\s+const\s+char\s+\w+\s*\[)[^\]]*\]\s*=\s*"[^"\n]*"\s*;', r"\1];", pre, flags=re.M)
    # constants
    masked = {i for k in hr if isinstance(k, int) for i in range(k, k + 4)}
    fr = eh.frame_of(img, head) if size >= 40 else None
    if fr: masked |= set(range(fr.push_at - head + 1, fr.push_at - head + 5))
    H, W = (img.data[img.off(v):img.off(v) + size] for v in (head, tw)); cons = list(flits)
    lay, ti = [], {a - tw: t for a, _, t in img.disasm(tw, size)}
    for a, bb, txt in img.disasm(head, size):
        o = a - head
        if o >= size: break
        if not any(H[q] != W[q] and q not in masked for q in range(o, min(o + len(bb), size))): continue
        t2 = ti.get(o)
        if not t2: return f"twin decodes differently at +{o:#x}", []
        D = re.compile(r"\[(\w+)(?:([+-]0x[0-9a-f]+))?\]"); a1, a2 = D.search(txt), D.search(t2)
        if a1 and a2 and a1[0] != a2[0]:
            if a1[1] != a2[1] or a1[1] == "esp": return f"layout: {txt.strip()} / {t2.strip()}", []
            f1, f2 = (int(z[2] or "0", 16) for z in (a1, a2)); 
            if any(lit(z[1]) == f1 for z in NUM.finditer(body)) and f1 > 9: cons.append((o, f1, f2))    # *(int *)((char *)this + f1)
            else: lay.append((f1, f2 - f1))
        rest = lambda z: D.sub("", z)
        if rest(txt) != rest(t2):
            I = re.compile(r"(?:,|push\s+|ret\s+)(0x[0-9a-f]+)$"); m1, m2 = I.search(rest(txt).strip()), I.search(rest(t2).strip())
            if not m1 or not m2: return f"differs: {txt.strip()} / {t2.strip()}", []
            cons.append((o, int(m1[1], 16), int(m2[1], 16)))
    # a field at another offset: At_(field, delta), the field found by trial
    bodies = [body]
    if lay:
        want = dict(lay)
        if any(want[f] != q for f, q in lay): return f"layout: one field, two offsets {lay}", []
        decl = re.sub(r"\([^()]*\)", "()", pre)
        mem = [w for w in dict.fromkeys(re.findall(r"\b[A-Za-z_]\w*\b(?!\s*\()", body)) if re.search(r"[\s*&]" + w + r"\s*(?:\[[^\]]*\])?\s*[;,]", decl) and w not in (cls, "this") and w not in ren.values() and not re.search(r"extern[^;]*\b" + w + r"\b", decl)]
        if not mem: return f"layout: no field names for {lay}", []
        pre += "\ntemplate<class T> inline T &At_(T &x, int d) { return *(T *)((char *)&x + d); }\n"; bodies = []
        for pick in itertools.islice(itertools.permutations(mem, min(len(want), len(mem))), 24):
            b = body
            for w, (f, q) in zip(pick, sorted(want.items())):
                b = re.sub(r"((?:\b\w+(?:->|\.))*)\b" + w + r"\b(?!\s*\()", lambda z: f"At_({z[0]}, {q})", b)
            bodies.append(b)
    out = []
    for body in bodies:
        toks = [(m.start(), m.end(), m[1], lit(m[1])) for m in NUM.finditer(body) if not re.search(r"At_\([^()]*, $", body[:m.start()])]
        toks += [(m.start(), m.end(), m[0], 0xffffffff & -lit(m[0][1:])) for m in re.finditer(r"-\d+\b(?!\.)", body)]
        groups = {}
        for o, h, t in cons: groups.setdefault(h, []).append(t)
        opts = []
        for h, ts in groups.items():
            c = [x for x in toks if x[3] == h]
            if not c: return f"constant {h:#x} -> {ts[0]:#x} not a literal in the body", []
            if len(c) < len(ts) and len(set(ts)) > 1: return f"constant {h:#x}: {len(ts)} uses, {len(c)} literals", []
            if len(set(ts)) == 1: opts.append([[(x, ts[0]) for x in s] for n in range(1, min(len(c), len(ts)) + 1) for s in itertools.combinations(c, n)][::-1][:6])
            else: opts.append([list(zip(s, p)) for s in itertools.combinations(c, len(ts)) for p in itertools.permutations(ts)][:12])
        for combo in itertools.islice(itertools.product(*opts), 24 if len(bodies) == 1 else 4):
            b = body
            for (s, e, tok, _), v in sorted((x for g in combo for x in g), key=lambda x: -x[0][0]):
                b = b[:s] + (fnum(v) if "." in tok else hex(v)) + b[e:]
            out.append(f'/* twin of {head:08X} (auto_twin.py) */\n#include "tw3_{tw:X}.h"\n' + re.sub(r"\b" + cls + r"\b", K, defs + b) + "\n")
    s = re.sub(r"(?<![A-Za-z0-9_])" + cls + r"(?=@)|(?<=[@UV])" + cls + r"(?=@)|(?<=\?\?[01])" + cls + r"(?=@@)", K, frow[4])
    for a, b in ren.items(): s = re.sub(r"(?<=[@UV])" + a + r"(?=@)", b, s)
    rows.insert(0, ("func", f"FUN_{tw:08x}", f"{tw:08X}", str(size), s))
    return "#pragma once\n" + re.sub(r"\b" + cls + r"\b", K, pre) + "\n", (out, list(dict.fromkeys(rows)))


def main():
    prom = "--promote" in sys.argv; only = {a.upper() for a in sys.argv[1:] if not a.startswith("-")}; ok = 0
    for l in open(os.path.join(ME, "twins.tsv")):
        h, _, size, _, vs = l.rstrip("\n").split("\t"); head = int(h, 16)
        frow = next((r for r in by_va[head] if r[0] == "func"))
        for v in vs.split():
            if only and h not in only and v not in only: continue
            r, x = make(head, int(size), int(v, 16), frow)
            if not x: print(f"{h} -> {v}: skip, {r}", flush=True); continue
            txts, rows = x; base = f"{OUT}/{v}"
            hf, sf = f"{OUT}/tw3_{v}.h", f"{base}_stubs.txt"; open(hf, "w").write(r)
            if os.path.exists(sf): os.remove(sf)
            open(base + ".tsv", "w").write("".join("\t".join(q) + "\n" for q in rows)); res = ""
            for i, t in enumerate(txts):
                open(base + ".cpp", "w").write(t)
                p = subprocess.run([sys.executable, "try.py", base + ".cpp", f"FUN_{int(v, 16):08x}", "--rows", base + ".tsv", "--quiet", "--no-equiv", "--note", f"auto_twin of {h}"], capture_output=True, text=True, env=dict(os.environ, U9_KEEP_STUBS=sf)).stdout
                res = next((q for q in p.splitlines() if re.match("PASS|FAIL|COMPILE|LINK", q)), p[-150:])
                if res.startswith(("COMPILE", "LINK")): res += " " + " | ".join(re.findall(r"error \w+: .*", p)[:2])[:260]
                if res.startswith("PASS"): ok += 1; break
            print(f"{h} -> {v}: {res}", flush=True)
            if prom and res.startswith("PASS"):
                fix = lambda q: re.sub(r'#include "[^"]*tw3_(\w+)\.h"', r'#include "cls/tw3_\1.h"', q)
                new = {f"include/cls/tw3_{v}.h": r, f"src/tw3_{v.lower()}.cpp": fix(t)}
                if os.path.exists(sf): new[f"src/cls_stubs_tw3_{v.lower()}.cpp"] = fix(open(sf).read())
                for f, q in new.items(): open(f, "w").write(q)
                cm = open(".try/cand.map", errors="replace").read()     # build.py stops on a row whose symbol is in no object
                rows = [q for q in rows if q[0] == "func" or re.search(r"\s" + re.escape(q[4]) + r"\s", cm)]
                old = open("manifest.tsv").read(); have = {tuple(q.split("\t")[2:5:2]) for q in old.splitlines()}
                open("manifest.tsv", "a").write("".join("\t".join(q) + "\n" for q in rows if (q[2], q[4]) not in have))
                p = subprocess.run([sys.executable, "try.py", f"src/tw3_{v.lower()}.cpp", f"FUN_{int(v, 16):08x}", "--quiet", "--no-equiv"], capture_output=True, text=True, env=dict(os.environ, U9_NO_AUTOSTUB="1")).stdout
                if not re.search("^PASS", p, re.M):
                    for f in new: os.remove(f)
                    open("manifest.tsv", "w").write(old); ok -= 1
                    print("   NOT promoted: " + " | ".join(re.findall(r"^(?:FAIL.*)|error \w+: .*", p, re.M)[:2])[:260], flush=True)
    print(ok, "PASS")


main()
