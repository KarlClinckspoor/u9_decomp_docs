"""famgen.py: instantiate one matched family member for its byte-twins and verify each.

Usage:
  famgen.py --plan HEAD_VA [VA ...]
      Show the family (members from ../model_eval/families_full.tsv when no VAs are given),
      which members are already matched, and every call/jmp/absolute operand (body AND EH
      unwind funclets) whose target DIFFERS between members. Each differing target must be
      covered by a row of your template (see below), or famgen cannot instantiate it.
  famgen.py TEMPLATE.cpp TEMPLATE_ROWS.tsv HEAD_VA [VA ...] [--promote FILE.cpp] [--batch N]
      Instantiate and verify. Members default to the whole family (families_full.tsv);
      members already in manifest.tsv are skipped.

Template conventions:
  * Every identifier that must differ per member contains the head VA in upper-case hex
    (e.g. class H63AC70, ??1H63AC70@@QAE@XZ). famgen replaces that hex with each member's.
  * Every target that differs per member needs a row in TEMPLATE_ROWS whose name and cand
    symbol contain the hex: e.g. a per-member base dtor declared as `struct PBase_63AC70
    { ~PBase_63AC70(); };` with the row `stub PBase_63AC70_dtor <va> 0 ??1PBase_63AC70@@QAE@XZ`.
    Such a row may alias an address already in manifest.tsv; that is fine.
  * Strings that differ per member (class names passed to SetName, ...): declare
    `extern const char str_63AC70[];` with a `bss str_63AC70 <va> <len> _str_63AC70` row.
  * Constants that differ per member (`--plan` lists them): write FAMIMM(off, head_value[, scale
    [, width]]) and put `#define FAMIMM(off, v) (v)` in the shared part (VC5 has no variadic
    macros: give the macro as many parameters as your uses have, e.g. FAMIMM(off, v, s)). famgen replaces each FAMIMM(...) with
    the member's value: the little-endian `width`-byte (default 4) signed value at byte `off` of
    the member, divided by `scale` (default 1; e.g. an element size when the code adds index*size).
  * Float constants that differ per member (e.g. `push 0x41a00000` = 20.0f as an argument):
    FAMFLT(off, 20.0f) with `#define FAMFLT(off, v) (v)`; famgen writes the member's float.
  * Optional: a line `// @member` splits the template into a shared part (declarations used by
    every member, emitted once) and the per-member part. Then members are verified in batches
    (one compile + link per batch of N, default 40) instead of one try.py run each.
Rows are remapped by byte offset: the member's row address is what the member references at
the offset where the head references the row's address. try.py logs every run with the note
"famgen from <HEX>"; those runs do not count against an eval run's attempt budget (only when
U9_FAMGEN is famgen's own pid, i.e. try.py's parent; a worker passing the note itself is counted).
With --promote, passing instances are appended to src/FILE.cpp and their rows to manifest.tsv
(run build.py afterwards).
"""
import os, re, struct, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import eh, mcheck

FAMILIES = os.path.join(HERE, '..', 'model_eval', 'families_full.tsv')
LOOSE = os.path.join(HERE, '..', 'model_eval', 'families_loose.tsv')


def refs(img, va, size):
    """key -> referenced address. Body: call/jmp rel32 and image-range absolute operands,
    keyed by byte offset (the /GX thunk push is skipped: EH tables are checked separately).
    Funclets: keyed ('u', unwind index, byte offset)."""
    out = {}
    fr = eh.frame_of(img, va)
    skip = fr.push_at - va + 1 if fr else -1          # the thunk operand of push <thunk>
    for a, bb, txt in img.disasm(va, size):
        o = a - va
        if o >= size:
            break
        if bb[0] in (0xE8, 0xE9) and len(bb) == 5:
            t = (a + 5 + int.from_bytes(bb[1:5], 'little', signed=True)) & 0xFFFFFFFF
            if not va <= t < va + size:          # a jump inside the function is not a target
                out[o + 1] = t
            continue
        for j in range(1, len(bb) - 3):
            v = int.from_bytes(bb[j:j+4], 'little')
            if 0x400000 <= v < 0x1400000 and o + j != skip and f"{v:#x}" in txt:
                out[o + j] = v
    if fr:
        try:
            t = eh.read_funcinfo(img, fr.funcinfo)
        except ValueError:
            return out
        for k, (_, act) in enumerate(t['unwind']):
            if not act:
                continue
            for a, bb, txt in eh.funclet_ins(img, act):
                if bb[0] in (0xE8, 0xE9) and len(bb) == 5:
                    out[('u', k, a - act)] = (a + 5 + int.from_bytes(bb[1:5], 'little', signed=True)) & 0xFFFFFFFF
                else:
                    for j in range(1, len(bb) - 3):
                        v = int.from_bytes(bb[j:j+4], 'little')
                        if 0x400000 <= v < 0x1400000 and f"{v:#x}" in txt:
                            out[('u', k, a - act + j)] = v
    return out


def funclet_sig(img, va):
    """EH unwind funclet bytes with call/jmp targets and absolute operands masked."""
    fr = eh.frame_of(img, va)
    if not fr:
        return b''
    sig = bytearray()
    for _, act in eh.read_funcinfo(img, fr.funcinfo)['unwind']:
        for a, bb, txt in (eh.funclet_ins(img, act) if act else []):
            bb = bytearray(bb)
            if bb[0] in (0xE8, 0xE9) and len(bb) == 5:
                bb[1:5] = b'\0' * 4
            for j in range(1, len(bb) - 3):
                v = int.from_bytes(bb[j:j+4], 'little')
                if 0x400000 <= v < 0x1400000 and f"{v:#x}" in txt:
                    bb[j:j+4] = b'\0' * 4
            sig += bb
        sig += b'|'
    return bytes(sig)


def family_of(va, others=()):
    """Members from the loose families (constants masked too; FAMIMM covers them) if listed
    there, else from the strict families."""
    for path, col in ((LOOSE, 3), (FAMILIES, 4)):
        if not os.path.exists(path):
            continue
        for line in open(path):
            f = line.rstrip('\n').split('\t')
            vas = [int(x, 16) for x in f[col].split()]
            if va in vas or any(o in vas for o in others):
                return int(f[1]), ([va] if va not in vas else []) + vas
    raise SystemExit(f"{va:#x} is in no family of {LOOSE} or {FAMILIES}")


def manifest():
    rows = [l.split('\t') for l in open(os.path.join(HERE, 'manifest.tsv')) if l.strip() and not l.startswith('#')]
    names = {}
    for r in rows:
        names.setdefault(int(r[2], 16), r[1])
    return {int(r[2], 16) for r in rows if r[0] == 'func'}, names


def keyname(k):
    return f"+{k:#x}" if isinstance(k, int) else f"unwind[{k[1]}]+{k[2]:#x}"


def plan(head, members):
    img = eh.Image(mcheck.ORIG)
    size, fam = family_of(head, members)
    members = members or fam
    if head not in members:
        members = [head] + members
    done, names = manifest()
    todo = [m for m in members if m not in done]
    print(f"family of {head:#x}: {len(members)} members x {size} B; already matched: "
          f"{len(members) - len(todo)}; to do: {len(todo)}")
    print("members: " + ' '.join(f"{m:X}" for m in members))
    sigs = {}
    for m in members:
        sigs.setdefault(funclet_sig(img, m), []).append(m)
    if len(sigs) > 1:
        print(f"WARNING: EH funclet code differs between members ({len(sigs)} variants; one template "
              f"cannot cover them all). Head's variant: "
              + ' '.join(f"{m:X}" for m in sigs[funclet_sig(img, head)]))
    hr = refs(img, head, size)
    allr = {m: refs(img, m, size) for m in members}
    masked = set()
    for r in allr.values():
        for k in r:
            if isinstance(k, int):
                masked |= set(range(k, k + 4))
    fr = eh.frame_of(img, head)
    if fr:
        masked |= set(range(fr.push_at - head + 1, fr.push_at - head + 5))
    hb = img.data[img.off(head):img.off(head) + size]
    diff = sorted({i for m in members for i, (x, y) in
                   enumerate(zip(hb, img.data[img.off(m):img.off(m) + size])) if x != y and i not in masked})
    if diff:
        print("CONSTANTS that differ per member (not addresses) -> write them as FAMIMM(off, head_value"
              "[, scale[, width]]) in the template (FAMFLT(off, value) for a float):")
        for a, bb, txt in img.disasm(head, size):
            o = a - head
            hit = [i for i in diff if o <= i < o + len(bb)]
            if hit and o < size:
                print(f"  +{o:#x} {bb.hex():<16} {txt}   differing bytes at +{hit[0]:#x}..+{hit[-1]:#x}")
    print("operands (head target; 'varies' = differs between members -> needs a hex-named row):")
    for k in sorted(hr, key=lambda k: (isinstance(k, tuple), k if isinstance(k, int) else k[1:])):
        vals = {allr[m].get(k) for m in members}
        tag = 'varies' if len(vals) > 1 else 'same  '
        print(f"  {keyname(k):>16}  {hr[k]:#010x}  {tag}  {names.get(hr[k], '')}"
              + (f"  ({len(vals)} distinct)" if len(vals) > 1 else ''))


def instantiate(src, rows, thex, m, hrefs, mrefs, fsize):
    """-> (source, rows) for member m, or (None, reason)."""
    mhex = f"{m:X}"
    out, covered = [], set()
    for r in rows:
        r = list(r)
        if r[0] == 'func':
            r[1] = r[1].replace(thex, mhex).replace(thex.lower(), mhex.lower())
            r[2] = f"{m:08X}"; r[3] = str(fsize)
        else:
            old = int(r[2], 16)
            offs = [k for k, v in hrefs.items() if v == old]
            covered |= set(offs)
            if offs:
                new = {mrefs.get(k) for k in offs}
                if len(new) != 1 or None in new:
                    return None, f"row {r[1]}: member offsets disagree {new}"
                nv = new.pop()
                if nv != old and thex not in r[4]:
                    return None, f"row {r[1]} varies per member but its cand symbol lacks {thex}"
                r[2] = f"{nv:08X}"
                r[1] = r[1].replace(thex, mhex) if thex in r[1] else (r[1] if nv == old else f"{r[1]}_{mhex}")
        r[4] = r[4].replace(thex, mhex)
        out.append(r)
    unc = [k for k in hrefs if k not in covered and mrefs.get(k) != hrefs[k]]
    if unc:
        return None, "uncovered differing operand(s): " + ', '.join(
            f"{keyname(k)} {hrefs[k]:#x}->{(mrefs.get(k) or 0):#x}" for k in unc)
    msrc = src.replace(thex, mhex)
    for mm in reversed(list(FAMIMM.finditer(msrc))):
        off = int(mm.group(1), 0); scale = int(mm.group(3) or '1', 0); width = int(mm.group(4) or '4', 0)
        raw = int.from_bytes(img_global.data[img_global.off(m) + off:img_global.off(m) + off + width], 'little', signed=True)
        if raw % scale:
            return None, f"FAMIMM at +{off:#x}: {raw:#x} not a multiple of {scale}"
        msrc = msrc[:mm.start()] + hex(raw // scale) + msrc[mm.end():]
    for mm in reversed(list(FAMFLT.finditer(msrc))):
        off = int(mm.group(1), 0)
        o = img_global.off(m) + off
        val = struct.unpack('<f', img_global.data[o:o + 4])[0]
        msrc = msrc[:mm.start()] + repr(val) + 'f' + msrc[mm.end():]
    return msrc, out


FAMFLT = re.compile(r'FAMFLT\(\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*([^,()]+?)\s*\)')
FAMIMM = re.compile(r'FAMIMM\(\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*([^,()]+?)\s*(?:,\s*(0x[0-9a-fA-F]+|\d+)\s*)?(?:,\s*(\d)\s*)?\)')
img_global = None


def run_try(path, rows_path, thex, names=()):
    res = subprocess.run([sys.executable, 'try.py', path, *names, '--rows', rows_path, '--quiet',
                          '--note', f'famgen from {thex}'], capture_output=True, text=True, cwd=HERE,
                         env=dict(os.environ, U9_FAMGEN=str(os.getpid()))).stdout
    return res


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 2
    if a[0] == '--plan':
        plan(int(a[1], 16), [int(x, 16) for x in a[2:]]); return 0
    promote = batch = None
    if '--promote' in a:
        k = a.index('--promote'); promote = a[k + 1]; del a[k:k + 2]
    if '--batch' in a:
        k = a.index('--batch'); batch = int(a[k + 1]); del a[k:k + 2]
    a = [x for x in a if x != '--include-done']
    tsrc, trows, tva = a[0], a[1], int(a[2], 16)
    global img_global
    img = img_global = eh.Image(mcheck.ORIG)
    src = open(tsrc).read()
    rows = [l.rstrip('\n').split('\t') for l in open(trows) if l.strip()]
    fsize = int(next(r for r in rows if r[0] == 'func')[3])
    members = [int(x, 16) for x in a[3:]]
    if not members:
        _, members = family_of(tva)
    done, _ = manifest()
    if '--include-done' in sys.argv:          # testing: re-verify already-matched members
        done = set()
    skipped = [m for m in members if m in done or m == tva]
    members = [m for m in members if m not in done and m != tva]
    print(f"{len(members)} member(s) to try ({len(skipped)} skipped: head or already matched)")
    hrefs = refs(img, tva, fsize)
    thex = f"{tva:X}"
    assert thex in src, f"template identifiers must contain {thex}"
    shared, per = (src.split('// @member', 1) if '// @member' in src else (None, src))
    if shared is not None and thex in shared:
        print(f"warning: the shared part (before // @member) contains {thex}; it is not instantiated")
    os.makedirs(os.path.join(HERE, 'scratch'), exist_ok=True)
    inst = []
    for m in members:
        s, r = instantiate(per, rows, thex, m, hrefs, refs(img, m, fsize), fsize)
        if s is None:
            print(f"{m:X}: SKIP {r}")
        else:
            inst.append((m, s, r))
    passed = []
    if shared is not None:
        n = batch or 40
        for i in range(0, len(inst), n):
            chunk = inst[i:i + n]
            tag = f"{thex}_b{i // n}"
            sp, rp = f"scratch/famb_{tag}.cpp", f"scratch/famb_{tag}.tsv"
            open(os.path.join(HERE, sp), 'w').write(shared + ''.join(s for _, s, _ in chunk))
            seen, rl = set(), []
            for _, _, rs in chunk:
                for r in rs:
                    l = '\t'.join(r)
                    if l not in seen:
                        seen.add(l); rl.append(l)
            open(os.path.join(HERE, rp), 'w').write(''.join(l + '\n' for l in rl))
            fnames = [next(r for r in rs if r[0] == 'func')[1] for _, _, rs in chunk]
            res = run_try(sp, rp, thex)
            verdict = {}
            for l in res.splitlines():
                mm = re.match(r'(PASS|FAIL) (\S+) ', l)
                if mm:
                    verdict[mm.group(2)] = l
            if not verdict:
                print(f"batch {tag}: no verdicts\n{res.strip()[-1500:]}")
            for (m, s, rs), fn in zip(chunk, fnames):
                line = verdict.get(fn, 'MISSING (not checked)')
                print(f"{m:X}: {line}")
                if line.startswith('PASS'):
                    passed.append((s, rs))
    else:
        for m, s, rs in inst:
            mhex = f"{m:X}"
            sp, rp = f"scratch/fam_{mhex}.cpp", f"scratch/fam_{mhex}.tsv"
            open(os.path.join(HERE, sp), 'w').write(s)
            open(os.path.join(HERE, rp), 'w').write(''.join('\t'.join(r) + '\n' for r in rs))
            fn = next(r for r in rs if r[0] == 'func')[1]
            res = run_try(sp, rp, thex, [fn])
            line = next((l for l in res.splitlines() if l.startswith(('PASS', 'FAIL', 'LINK', 'COMPILE'))),
                        res.strip()[-200:])
            print(f"{mhex}: {line}")
            if line.startswith('PASS'):
                passed.append((s, rs))
    print(f"{len(passed)}/{len(members)} passed")
    if promote and passed:
        if shared is None:
            raise SystemExit("--promote needs a template with a // @member line (shared part once)")
        p = os.path.join(HERE, 'src', promote)
        if os.path.exists(p):
            raise SystemExit(f"src/{promote} exists; promote into a new file")
        hs, hr = instantiate(per, rows, thex, tva, hrefs, hrefs, fsize)
        allp = ([] if tva in done else [(hs, hr)]) + passed
        with open(p, 'w') as f:
            f.write(f"/* Family of 0x{thex} ({fsize} B): {len(allp)} members byte-matched from one template\n"
                    f" * (famgen.py; template {os.path.basename(tsrc)}). Shared declarations first. */\n")
            f.write(shared.rstrip('\n') + '\n')
            for s_, _ in allp:
                f.write('\n' + s_.strip('\n') + '\n')
        mpath = os.path.join(HERE, 'manifest.tsv')
        backup = open(mpath).read()
        man = backup.splitlines()
        have = {tuple(x.split('\t')[2:5:2]) for x in man if x.count('\t') >= 4}
        with open(os.path.join(HERE, 'manifest.tsv'), 'a') as f:
            for _, rs in allp:
                for r in rs:
                    if r[0] == 'func' or (r[2], r[4]) not in have:
                        have.add((r[2], r[4]))
                        f.write('\t'.join(r) + '\n')
        # the promoted file as a whole (head + members together) must pass, else roll back
        res = subprocess.run([sys.executable, 'try.py', os.path.join('src', promote), '--quiet',
                              '--note', f'famgen from {thex} promote check'],
                             capture_output=True, text=True, cwd=HERE,
                         env=dict(os.environ, U9_FAMGEN=str(os.getpid()))).stdout
        npass = sum(1 for l in res.splitlines() if l.startswith('PASS'))
        if npass != len(allp) or any(l.startswith(('FAIL', 'COMPILE', 'LINK')) for l in res.splitlines()):
            os.remove(p); open(mpath, 'w').write(backup)
            print(f"PROMOTE ROLLED BACK: src/{promote} gave {npass}/{len(allp)} PASS as a whole file\n"
                  + res.strip()[-1200:])
            return 1
        print(f"promoted {len(allp)} into src/{promote} + manifest.tsv (whole-file check {npass} PASS); run build.py")

if __name__ == '__main__':
    main()
