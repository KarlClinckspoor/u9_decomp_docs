"""Shared VC5 SP3 toolchain driver for build.py / try.py / perm.py.

Speed note: every `wine` call that has to start its own wineserver leaves that
server holding the inherited stdout/stderr pipes until it idles out (~2-3 s), so
subprocess.run(capture_output=True) blocks for that long on EVERY compile.
ensure_wineserver() starts one persistent server with its output sent to
/dev/null first; afterwards each CL/LINK call returns as soon as it finishes
(full rebuild ~45 s -> ~10 s). It also boots wine's services once with
/dev/null output (see the warm-up comment), or captured calls hang forever.
"""
import tempfile
import os, subprocess, shutil, hashlib, re

import ver

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
U9 = ROOT
TC = os.path.join(U9, "toolchain")
CL = os.path.join(TC, "msvc5-sp3", "BIN", "CL.EXE")
LINK = os.path.join(TC, "vc5link", "link.exe")
ORIG_EXE = ver.ORIG

BASE_FLAGS = ["/O2", "/GX"]

ENV = dict(os.environ,
           WINEPREFIX=os.path.join(TC, "wineprefix"),
           WINEDEBUG="-all")

_WINESERVER_STARTED = False


def _find_wineserver():
    for c in ("wineserver", "wineserver-stable"):
        p = shutil.which(c)
        if p:
            return p
    for p in ("/usr/lib/x86_64-linux-gnu/wine/wineserver",
              "/usr/lib/wine/wineserver", "/usr/lib/i386-linux-gnu/wine/wineserver"):
        if os.path.exists(p):
            return p
    return None


def ensure_wineserver(persist_seconds=300):
    """Start (or extend) a persistent wineserver for this prefix. Idempotent."""
    global _WINESERVER_STARTED
    if _WINESERVER_STARTED:
        return
    ws = _find_wineserver()
    if ws:
        # -p keeps the server alive after the last client exits. With no server
        # running it stays in the foreground, so launch it detached; if one is
        # already running it just extends that one's lifetime and exits.
        subprocess.Popen([ws, "-p%d" % persist_seconds], env=ENV,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        import time; time.sleep(0.3)
    # Warm-up: the first wine call of a session also boots wine's background
    # services (services.exe, rpcss, winedevice...). They inherit the caller's
    # stdout/stderr, and with a persistent server they never exit, so a later
    # capture_output call would block forever. Boot them here with /dev/null.
    subprocess.run(["wine", "cmd", "/c", "exit"], env=ENV, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    _WINESERVER_STARTED = True


def run(cmd, extra_env=None, cwd=ROOT):
    ensure_wineserver()
    e = dict(ENV, **(extra_env or {}))
    return subprocess.run(cmd, cwd=cwd, env=e, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)


def sources():
    """every C++ file of the program (src/**) and the placeholder files (stubs/), sorted by file name: the order of linking"""
    import glob
    return sorted(glob.glob(os.path.join(ROOT, "src", "**", "*.cpp"), recursive=True) + glob.glob(os.path.join(ROOT, "stubs", "*.cpp")), key=os.path.basename)


def _marker_flags(src):
    """Flags from a '// vc5flags: /Od ...' line in the first 5 lines of src."""
    try:
        p = src if os.path.isabs(src) else os.path.join(ROOT, src)
        with open(p, errors="replace") as f:
            for _ in range(5):
                ln = f.readline()
                if ln.startswith("// vc5flags:"):
                    return re.findall(r"(?<!\S)/\S+", ln.split(":", 1)[1].split("   ")[0])
    except OSError:
        pass
    return []


def flags_for(src, extra=None):
    return (BASE_FLAGS + ver.flags(src) + _marker_flags(src) + list(extra or []))


def compile_one(src, obj, extra_flags=None, include="include", cwd=ROOT):
    """Compile src -> obj. Paths relative to cwd are fine. Returns CompletedProcess."""
    return run(["wine", CL, "/c", "/nologo"] + flags_for(src, extra_flags) +
               ["/I" + include, src, "/Fo" + obj], cwd=cwd)


ABS_OBJ = os.path.join(ROOT, 'build', 'obj', "_abssyms.obj")
# CRT absolute symbols (value, not address). /GX frames read the SEH chain head as
# `mov eax,fs:__except_list`; the CRT defines it `equ 0`. A C variable would give a
# real address, so it is emitted here as an IMAGE_SYM_ABSOLUTE symbol instead.
ABS_SYMS = {"__except_list": 0}


def _write_abs_obj(path):
    import struct
    syms, strtab = b"", b""
    for name, value in ABS_SYMS.items():
        nb = name.encode()
        if len(nb) <= 8:
            sname = nb.ljust(8, b"\0")
        else:
            sname = struct.pack("<II", 0, 4 + len(strtab))
            strtab += nb + b"\0"
        # value, section -1 (absolute), type 0, class 2 (external), 0 aux
        syms += sname + struct.pack("<IhHBB", value, -1, 0, 2, 0)
    hdr = struct.pack("<HHIIIHH", 0x14C, 0, 0, 20, len(ABS_SYMS), 0, 0)
    blob = hdr + syms + struct.pack("<I", 4 + len(strtab)) + strtab
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path) or open(path, "rb").read() != blob:
        with open(path, "wb") as f:
            f.write(blob)


CODE_OBJ = os.path.join(ROOT, 'build', 'obj', "_crtcode.obj")
# Compiler-generated CRT helpers that VC5 calls by name but that our /nodefaultlib link lacks
# (the VC5 linker rejects /alternatename). Each is a bare `ret N` here; a stub row maps the
# name to the original CRT address, so mcheck compares calls to it like any mapped callee.
CODE_SYMS = {
    "??_L@YGXPAXIHP6EX0@Z1@Z": 0x14,   # eh vector constructor iterator, orig 0x710FB0 (ret 0x14)
    "??_M@YGXPAXIHP6EX0@Z@Z": 0x10,    # eh vector destructor iterator, orig 0x710E70 (ret 0x10)
}


def _write_code_obj(path):
    import struct
    text, syms, strtab = b"", b"", b""
    for name, pop in CODE_SYMS.items():
        off = len(text)
        text += b"\xC2" + struct.pack("<H", pop) + b"\xCC" * 13      # ret N, 16-byte slot
        nb = name.encode()
        sname = nb.ljust(8, b"\0") if len(nb) <= 8 else struct.pack("<II", 0, 4 + len(strtab))
        if len(nb) > 8:
            strtab += nb + b"\0"
        syms += sname + struct.pack("<IhHBB", off, 1, 0x20, 2, 0)     # section 1, function, external
    nsym = len(CODE_SYMS)
    raw = 20 + 40
    sec = b".text\0\0\0" + struct.pack("<IIIIIIHHI", 0, 0, len(text), raw, 0, 0, 0, 0, 0x60500020)
    symptr = raw + len(text)
    hdr = struct.pack("<HHIIIHH", 0x14C, 1, 0, symptr, nsym, 0, 0)
    blob = hdr + sec + text + syms + struct.pack("<I", 4 + len(strtab)) + strtab
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path) or open(path, "rb").read() != blob:
        with open(path, "wb") as f:
            f.write(blob)


def _write_ver_obj():
    """Placeholders of an older version: config/versions/V/stubs.txt lists the names (as the linker prints them, 'func' or
    'data' behind a tab) that only this version uses and that no source defines. Written by verstubs.py. Returns the object or None."""
    import struct
    lst = os.path.join(ROOT, "config", "versions", ver.V, "stubs.txt")
    if ver.V == ver.BASE or not os.path.exists(lst):
        return None
    L = [l.rstrip("\n").split("\t") for l in open(lst) if l.strip() and l[0] != "#"]
    text, bss, syms, strtab = b"", 0, b"", b""
    for name, kind in L:
        if kind == "func": off, sec, ty = len(text), 1, 0x20; text += b"\xC3" + b"\xCC" * 15
        else: off, sec, ty = bss, 2, 0; bss += 64
        nb = name.encode()
        sname = nb.ljust(8, b"\0") if len(nb) <= 8 else struct.pack("<II", 0, 4 + len(strtab))
        if len(nb) > 8: strtab += nb + b"\0"
        syms += sname + struct.pack("<IhHBB", off, sec, ty, 2, 0)
    raw = 20 + 80
    secs = b".text\0\0\0" + struct.pack("<IIIIIIHHI", 0, 0, len(text), raw if text else 0, 0, 0, 0, 0, 0x60500020) + \
           b".bss\0\0\0\0" + struct.pack("<IIIIIIHHI", 0, 0, bss, 0, 0, 0, 0, 0, 0xC0300080)
    blob = struct.pack("<HHIIIHH", 0x14C, 2, 0, raw + len(text), len(L), 0, 0) + secs + text + syms + struct.pack("<I", 4 + len(strtab)) + strtab
    path = ver.build("obj", "_verstubs.obj"); os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path) or open(path, "rb").read() != blob:
        with open(path + ".tmp", "wb") as f: f.write(blob)
        os.replace(path + ".tmp", path)
    return path


def link(objs, out, cwd=ROOT):
    """Link objs (+ the CRT absolute-symbol and helper-code objs) -> out (+ .map)."""
    _write_abs_obj(ABS_OBJ)
    _write_code_obj(CODE_OBJ)
    vo = _write_ver_obj()
    import asmobj
    ao = [os.path.relpath(o, cwd) for o in asmobj.build()]                     # hand-written assembly of the renderer (src/**/*.s)
    # object list in a response file: with 944 sources the command line passed Windows' 32767-character limit and
    # link.exe failed without any message (2026-12-12)
    fd, rsp = tempfile.mkstemp(suffix=".rsp", prefix="link_", dir=cwd)
    try:
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(list(objs) + [os.path.relpath(ABS_OBJ, cwd), os.path.relpath(CODE_OBJ, cwd)] + ao + ([os.path.relpath(vo, cwd)] if vo else [])) + "\n")
        return run(["wine", LINK, "/nologo", "/map", "/opt:noref", "/nodefaultlib",
                    "/entry:main", "/subsystem:console", "/base:0x400000",
                    "/out:" + out, "@" + os.path.basename(rsp)],
                   extra_env={"WINEDLLOVERRIDES": "msvcrt=n,b"}, cwd=cwd)
    finally:
        os.unlink(rsp)


def include_stamp(include_dir=os.path.join(ROOT, "include")):
    """Newest mtime among headers (an edited header invalidates every obj)."""
    m = 0.0
    for dp, _, fs in os.walk(include_dir):
        for f in fs:
            m = max(m, os.path.getmtime(os.path.join(dp, f)))
    return m


_DEPS = {}


def deps_of(path, include_dir=os.path.join(ROOT, "include")):
    """Every project header `path` includes, directly or not (quoted includes, resolved like cl does: the
    including file's folder, then include/). None if one cannot be resolved: caller falls back to all headers."""
    path = os.path.abspath(path)
    if path in _DEPS:
        return _DEPS[path]
    seen, todo = set(), [path]
    while todo:
        p = todo.pop()
        with open(p, errors="replace") as f:
            txt = f.read()
        for kind, inc in re.findall(r'^[ \t]*#[ \t]*include[ \t]*(["<])([^">\n]+)[">]', txt, re.M):
            inc = inc.replace("\\", "/")
            cands = [os.path.normpath(os.path.join(d, inc)) for d in
                     ([os.path.dirname(p), os.path.dirname(path)] if kind == '"' else []) + [include_dir]]
            hit = next((c for c in cands if os.path.exists(c)), None)
            if hit is None:
                if kind == '"':
                    _DEPS[path] = None
                    return None
                continue                     # <toolchain header>
            if hit not in seen:
                seen.add(hit); todo.append(hit)
    _DEPS[path] = seen
    return seen


def dep_stamp(src):
    """Newest mtime among the headers src really includes (all headers if that cannot be resolved)."""
    d = deps_of(src)
    return include_stamp() if d is None else max((os.path.getmtime(h) for h in d), default=0.0)


def dep_sha1(src):
    """Content hash of the headers src really includes plus the compile command (per-TU build key)."""
    d = deps_of(src)
    if d is None:
        return inputs_sha1()
    h = hashlib.sha1()
    for p in sorted(d):
        h.update(os.path.relpath(p, ROOT).encode() + b"\0" + open(p, "rb").read() + b"\0")
    import inspect                       # the command itself, not all of vc5.py (until 2026-12-25): the flags are in the key already
    h.update(f"{os.path.relpath(CL, ROOT)}\0{inspect.getsource(compile_one)}".encode())
    return h.hexdigest()


def inputs_sha1(include_dir=os.path.join(ROOT, "include")):
    """Content hash of everything besides src/ and the manifest that decides the build:
    every header under include/ and vc5.py itself (default flags, PER_FILE_FLAGS, toolchain)."""
    h = hashlib.sha1()
    for dp, ds, fs in os.walk(include_dir):
        ds.sort()
        for f in sorted(fs):
            p = os.path.join(dp, f)
            h.update(os.path.relpath(p, include_dir).encode() + b"\0")
            with open(p, "rb") as fh:
                h.update(fh.read())
    with open(os.path.abspath(__file__), "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()[:12]


def file_sha1(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:12]
