#!/usr/bin/env python3
"""join.py [--dir SUBSYSTEM] [--class NAME] [-j N] [--dry]: join the files of a class into one file where that changes no byte.
For every class the files with the same compiler options are added one after the other, in the order of their addresses. A file is added only if the joined source
compiles and every function, table and constant that the single object files define comes out with the same bytes and the same references. Otherwise it starts the next file.
Objects come from build/obj: run build.py before, and again afterwards (only that proves the whole program)."""
import os, sys, re, struct, collections, hashlib, tempfile, shutil
from concurrent.futures import ThreadPoolExecutor
import vc5
R = vc5.ROOT; rd = lambda p: open(p, encoding="latin1", newline="").read()
INC = re.compile(r'^[ \t]*#[ \t]*include[ \t]*["<][^">]+[">][^\n]*\n?', re.M)

def coff(path):
    """{symbol: (bytes, references)} of everything the object defines; names the compiler numbers itself are replaced by what they stand for"""
    d = open(path, "rb").read(); ns, _, so, n, oh = struct.unpack_from("<HIIIH", d, 2); S = []; st = so + 18 * n
    nm = lambda r: r[:8].rstrip(b"\0").decode("latin1") if r[:4] != b"\0" * 4 else d[st + struct.unpack_from("<I", r, 4)[0]:d.index(b"\0", st + struct.unpack_from("<I", r, 4)[0])].decode("latin1")
    for k in range(ns):
        h = d[20 + oh + 40 * k:60 + oh + 40 * k]; vs, va, rs, rp, rl, _, nr, _, fl = struct.unpack_from("<IIIIIIHHI", h, 8)
        S.append((h[:8].rstrip(b"\0").decode("latin1"), d[rp:rp + rs] if rp else b"\0" * rs, [struct.unpack_from("<IIH", d, rl + 10 * i) for i in range(nr)], fl))
    Y, i, by = {}, 0, collections.defaultdict(list)
    while i < n:
        r = d[so + 18 * i:so + 18 * i + 18]; v, sec, ty, cl, aux = struct.unpack_from("<IhHBB", r, 8); Y[i] = (nm(r), v, sec, ty, cl)
        if sec > 0 and not (cl == 3 and aux): by[sec].append((v, i))
        i += 1 + aux
    def end(sec, v): return min([x for x, _ in by[sec] if x > v and Y[_][0][:2] not in ("$L", "$E")] + [len(S[sec - 1][1])])
    def ref(i, depth=0):
        a, v, sec, ty, cl = Y[i]
        if sec <= 0: return a if sec == 0 else "%s=%d" % (a, v)
        if a.startswith(("$", "_$", "__real", ".", "?_C", "??_C")) or cl == 3:
            s = S[sec - 1]
            if s[0].startswith(".text"): return "code+%d" % (v - max([x for x, q in by[sec] if x <= v and Y[q][3] == 0x20] or [0]))
            if depth > 3: return "deep"
            e = end(sec, v); return hashlib.sha1(body(sec, v, e, depth + 1).encode("latin1")).hexdigest()
        return a
    def body(sec, a, b, depth=0):
        s = S[sec - 1]; return s[1][a:b].hex() + "|" + ";".join("%d:%s:%d" % (o - a, ref(q, depth), t) for o, q, t in s[2] if a <= o < b)
    out = {}
    for sec, L in by.items():
        if S[sec - 1][0].startswith((".debug", ".drectve")): continue
        for v, i in L:
            a, _, _, ty, cl = Y[i]
            if a.startswith("$") or a.startswith("."): continue
            e = min([x for x, q in L if x > v and (Y[q][3] == 0x20 or not S[sec - 1][0].startswith(".text")) and not Y[q][0].startswith("$")] + [len(S[sec - 1][1])])
            t = body(sec, v, e)
            if S[sec - 1][0].startswith(".text"): t = re.sub(r"^((?:[0-9a-f]{2})*?)(?:90|cc)*\|", r"\1|", t)
            if a.startswith("_$"): a = "init:" + hashlib.sha1(t.encode()).hexdigest()[:12]
            out[a] = (S[sec - 1][3] & 0x1000, t)
    return out

def text(files):
    """the joined source: options, all includes once, then the bodies"""
    flags = next((l for l in rd(files[0]).split("\n")[:5] if l.startswith("// vc5flags:")), ""); inc, bodies = [], []
    for f in files:
        t = rd(f)
        if len(files) > 1:
            head = re.match(r'(?:[ \t]*(?://[^\n]*|/\*(?:[^*]|\*(?!/))*\*/)?[ \t]*\r?\n|[ \t]*#[ \t]*include[^\n]*\n)*', t).group(0)
            for l in INC.findall(head):
                if l.strip() not in inc: inc.append(l.strip())
            t = "\n".join(l for l in INC.sub("", head).split("\n") if l.strip() and not l.startswith("// vc5flags:")) + "\n" + t[len(head):]
        bodies.append(t.strip("\n"))
    if len(files) == 1: return rd(files[0])
    return (flags.rstrip() + "\n" if flags else "") + "\n".join(inc) + "\n\n" + "\n\n".join(bodies) + "\n"

def group(key, files, A, dry):
    d, cls = key; T = tempfile.mkdtemp(prefix="join_", dir=R + "/build"); res, cur, base = [], [files[0][1]], coff(files[0][2])
    try:
        for _, f, o in files[1:]:
            b = coff(o); ok = all(base[k] == b[k] for k in set(base) & set(b) if base[k][0]) and not any(not base[k][0] for k in set(base) & set(b))
            if ok:
                p = T + "/t.cpp"; open(p, "w", encoding="latin1", newline="").write(text(cur + [f])); 
                fl = vc5.flags_for(cur[0]); q = vc5.run(["wine", vc5.CL, "/c", "/nologo"] + fl + ["/Iinclude", "/I" + d, os.path.relpath(p, R), "/Fo" + os.path.relpath(T + "/t.obj", R)], cwd=R)
                ok = q.returncode == 0
                if ok:
                    want = dict(base); want.update(b); got = coff(T + "/t.obj"); ok = all(got.get(k) == v for k, v in want.items()) and not any(k.startswith("?") and k not in want for k in got)       # no new copy of a shared function either (link clash, 2026-12-24)
                    if ok: cur.append(f); base = got
            if not ok: res.append(cur); cur, base = [f], b
        res.append(cur)
    finally: shutil.rmtree(T)
    return key, res

def main():
    a = sys.argv[1:]; opt = lambda k, x=None: a[a.index(k) + 1] if k in a else x; dry = "--dry" in a; os.chdir(R); vc5.ensure_wineserver()
    adr, G = {}, collections.defaultdict(list); names = {}
    for l in open("config/names.tsv", encoding="utf-8"):
        r = l.split("\t")
        if len(r) > 2: names[r[0]] = r[1]
    fixed = {l.rstrip().rsplit("@", 1)[1].lower() for l in open("config/manifest.tsv", encoding="latin1") if "_$" in l}      # rows that name their file
    for f in vc5.sources():
        f = os.path.relpath(f, R)
        if f.startswith("stubs/") or os.path.basename(f)[:-4].lower() in fixed or os.path.basename(f).startswith("GameWindow_49D4A0"): continue
        h = [int(x, 16) for x in re.findall(r"^// ([0-9A-F]{6}) ", rd(f), re.M)]; b = os.path.basename(f)[:-4]; o = "build/obj/%s.obj" % b
        if not h or not os.path.exists(o): continue
        c = collections.Counter(names.get("%X" % x, "-") for x in h).most_common(1)[0][0]
        if c == "-": c = re.sub(r"(_[0-9A-F]{6}|(?<=[a-z0-9])[A-Z]\w*)*$", "", b) or b
        G[(os.path.dirname(f), c, " ".join(vc5.flags_for(f)))].append((min(h), f, o))
    G = {k: sorted(v) for k, v in G.items() if len(v) > 1 and (not opt("--dir") or k[0] == "src/" + opt("--dir")) and (not opt("--class") or k[1] == opt("--class"))}
    print(sum(map(len, G.values())), "files in", len(G), "groups", flush=True); done = open("build/join.log", "a"); n0 = n1 = 0
    with ThreadPoolExecutor(int(opt("-j", "3"))) as ex:
        for i, ((d, c), res) in enumerate(ex.map(lambda k: group(k[:2], G[k], adr, dry), sorted(G))):
            n0 += sum(map(len, res)); n1 += len(res)
            for L in res:
                if len(L) < 2 or dry: continue
                t = text(L); m = min(int(x, 16) for f in L for x in re.findall(r"^// ([0-9A-F]{6}) ", rd(f), re.M)); n = "%s/%s.cpp" % (d, c)
                taken = lambda n: any(os.path.basename(x).lower() == os.path.basename(n).lower() for x in ALL if x not in L)
                if taken(n): n = "%s/%s_%06X.cpp" % (d, c, m)
                if taken(n): n = L[0]
                for f in L: os.remove(f); ALL.discard(f)
                open(n, "w", encoding="latin1", newline="").write(t); ALL.add(n); done.write(n + "\t" + " ".join(L) + "\n"); done.flush()
            if i % 50 == 49: print(i + 1, "groups:", n0, "files ->", n1, flush=True)
    print("files", n0, "->", n1)
ALL = {os.path.relpath(f, R) for f in vc5.sources()}
if __name__ == "__main__": main()
