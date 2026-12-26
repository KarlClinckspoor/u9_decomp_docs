"""equiv_gettexture118.py [N]: GetTexture of 1.18 (5AC010), the one function that is not byte-identical: original and candidate run on N random but well-formed caches
(linked lists, spare surfaces by size, unused entries). Calls are not run but logged with their arguments, answer with the same values and destroy eax, ecx, edx.
Compared: calls with arguments and all memory at each call, result, all memory at the end, saved registers, stack. Also prints which instructions were never run. Needs `make build V=118`."""
import os, random, re, struct, sys
os.environ['U9_VER'] = '118'
import capstone, pe, ver
from unicorn import *
from unicorn.x86_const import *
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000; SIZE = 1119; HEAP, STACK, STOP, VT, G = 0x10000000, 0x20000000, 0x30000000, 0x30001000, 0x30002000
SYM = '?GetTexture@Cache_5AAA50@@QAEPAUSurf_5AAF60@@PAUReq_5AAF60@@@Z'
cva = next(int(m[1], 16) for m in (re.match(r'\s*\d+:[0-9a-f]+\s+' + re.escape(SYM) + r'\s+([0-9a-f]{8})', l) for l in open(ver.build('candidate.map'))) if m)
def code(path, va):
    d = open(path, 'rb').read(); p = struct.unpack_from('<I', d, 60)[0]; n, oh = struct.unpack_from('<H', d, p + 6)[0], struct.unpack_from('<H', d, p + 20)[0]; base = struct.unpack_from('<I', d, p + 52)[0]
    for i in range(n):
        vs, v, rs, r = struct.unpack_from('<4I', d, p + 24 + oh + 40 * i + 8)
        if v <= va - base < v + rs: return bytearray(d[r + va - base - v:][:SIZE])
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.detail = True
class Side:
    def __init__(s, path, va):
        b = code(path, va); s.va = va; s.ins = list(md.disasm(bytes(b), va)); s.calls = {}; s.glob = []; s.off = [i.address - va for i in s.ins]
        for i in s.ins:
            if i.mnemonic == 'call' and i.bytes[0] == 0xE8: s.calls[i.address] = len(s.calls)
            for o in i.operands:
                z = o.imm if o.type == 2 else o.mem.disp if o.type == 3 and not o.mem.base and not o.mem.index else 0
                if 0x780000 < z & 0xffffffff < 0x1000000: s.glob.append((i.address - va, i.mnemonic, o.type)); k = bytes(i.bytes).index(struct.pack('<I', z & 0xffffffff)); struct.pack_into('<I', b, i.address - va + k, G + 16 * (len(s.glob) - 1))
        s.mu = mu = Uc(UC_ARCH_X86, UC_MODE_32); s.seen = set()
        mu.mem_map(va & ~0xfff, 0x2000); mu.mem_write(va, bytes(b)); mu.mem_map(HEAP, 0x10000); mu.mem_map(STACK, 0x4000); mu.mem_map(STOP, 0x3000)
        for k in range(32): mu.mem_write(VT + 4 * k, struct.pack('<I', STOP + 0x100 + k))
        for k in range(64): mu.mem_write(VT + 0x200 + 4 * k, struct.pack('<I', STOP + 0x200 + k))
        mu.hook_add(UC_HOOK_CODE, s.step)
    def rd(s, a, n=1): return struct.unpack('<%dI' % n, s.mu.mem_read(a, 4 * n))
    def step(s, mu, a, n, _):
        if a < STOP: s.seen.add(a - s.va)
        t = s.calls.get(a)
        if a == STOP: mu.emu_stop(); return
        if t is None and a < STOP: return
        sp = mu.reg_read(UC_X86_REG_ESP); ecx = mu.reg_read(UC_X86_REG_ECX)
        if t is not None: name, args = s.names[t]; base = sp; ret = a + n; back = sp
        else:
            k = a - STOP; name, args = ('device %x' % (4 * (k - 0x200)), 1) if k >= 0x200 else ('surface %x' % (4 * (k - 0x100)), {8: 1, 0x58: 2, 0x60: 1, 0x6c: 1}[4 * (k - 0x100)]); base = sp + 4; ret = s.rd(sp)[0]; back = sp + 4
        A = list(s.rd(base, args)); R = s.R; r = R.getrandbits(32); pop = args * 4
        if name == 'GetLevels': mu.mem_write(A[1], struct.pack('<I', s.skip)); mu.mem_write(A[2], struct.pack('<I', s.levels)); A[1] -= STACK; A[2] -= STACK
        elif name == 'GetHeader': r = s.hdr
        elif name in ('Create', 'new'): r = s.fresh; s.fresh += 0x40
        elif name == 'ShowError': pop = 0; A[3] = A[3] - G; s.log.append('text')
        elif name == 'surface 58':
            w = [R.getrandbits(32) for _ in range(31)]; H = bytes(mu.mem_read(s.hdr, 0x40)); s.log.append(bytes(mu.mem_read(A[1], 124)))
            if s.good: w[2] = struct.unpack_from('<i', H, 0x18)[0] >> (s.skip & 31) & 0xffffffff; w[3] = struct.unpack_from('<i', H, 0x14)[0] >> (s.skip & 31) & 0xffffffff; w[6] = s.levels + 1 & 0xffffffff
            mu.mem_write(A[1], struct.pack('<31I', *w)); A[1] -= STACK
        elif name == 'surface 60': r = R.choice((0, 0x887601c2))
        elif name == 'surface 6c': r = R.choice((0, 0x80004005))
        if name == 'new': pop = 0
        s.log.append((name, ecx if name in ('GetLevels', 'GetHeader', 'Create', 'Reload') or name[:6] == 'device' else 0, tuple(A), hash(bytes(mu.mem_read(HEAP, 0x10000)))))
        mu.reg_write(UC_X86_REG_EAX, r); mu.reg_write(UC_X86_REG_ECX, R.getrandbits(32)); mu.reg_write(UC_X86_REG_EDX, R.getrandbits(32)); mu.reg_write(UC_X86_REG_ESP, back + pop); mu.reg_write(UC_X86_REG_EIP, ret)
    def run(s, heap, seed, par):
        mu = s.mu; s.R = random.Random(seed); s.log = []; s.fresh = HEAP + 0xE000; s.hdr, s.skip, s.levels, s.good, this, req = par
        mu.mem_write(HEAP, heap); mu.mem_write(STACK, b'\xAA' * 0x4000); mu.mem_write(G, struct.pack('<I', HEAP + 0xF000) * 64); sp = STACK + 0x3000; mu.mem_write(sp, struct.pack('<2I', STOP, req)); sav = (0x11111111, 0x22222222, 0x33333333, 0x44444444)
        for r, v in zip((UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP), sav): mu.reg_write(r, v)
        for r, v in ((UC_X86_REG_ESP, sp), (UC_X86_REG_ECX, this), (UC_X86_REG_EAX, 0x5555), (UC_X86_REG_EDX, 0x6666)): mu.reg_write(r, v)
        mu.emu_start(s.va, STOP + 0x800, count=200000)
        assert mu.reg_read(UC_X86_REG_EIP) == STOP, 'did not return'
        return s.log, mu.reg_read(UC_X86_REG_EAX), [mu.reg_read(r) for r in (UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP)] == list(sav), mu.reg_read(UC_X86_REG_ESP), bytes(mu.mem_read(HEAP, 0x10000))
def world(R):
    h = bytearray(R.getrandbits(8) for _ in range(256)) * 256; p = lambda a, *v: struct.pack_into('<%dI' % len(v), h, a - HEAP, *[x & 0xffffffff for x in v]); top = [HEAP + 0x2000]
    def new(n): a = top[0]; top[0] += n + 15 & ~15; return a
    this, req, hdr, dev = HEAP, HEAP + 0x800, HEAP + 0x840, HEAP + 0x8C0; ids = [R.randrange(0, 200) * 64 + 5 for _ in range(4)] + [-1]; id_, sub, w, hh = R.choice(ids[:4]) if R.random() < .97 else -1, R.randrange(3), R.randrange(9), R.randrange(9); skip, lev = R.randrange(3), R.randrange(4)
    struct.pack_into('<4hB', h, req - HEAP + 8, id_, sub, w, hh, R.choice((0, 0x40, 0xff, 0xbf))); h[hdr - HEAP + 1] = R.randrange(2); h[hdr - HEAP + 0x2e] = R.randrange(2); p(hdr + 0x14, R.randrange(1, 512), R.randrange(1, 512)); p(dev, VT + 0x200)
    def chain(n, spare):
        es = [new(0x18) for _ in range(n)]
        for i, e in enumerate(es):
            s = new(16); p(s, VT); p(e, es[i + 1] if i + 1 < n else 0, es[i - 1] if i else 0); struct.pack_into('<2h6B', h, e - HEAP + 8, R.choice(ids[:4]), R.randrange(3), R.randrange(2), R.randrange(3), R.randrange(4), w, hh, R.randrange(2)); p(e + 0x14, s if spare or R.random() < .95 else 0)
            if spare and R.random() < .4: h[e - HEAP + 12:e - HEAP + 15] = bytes((h[hdr - HEAP + 1], skip, lev)); h[e - HEAP + 17] = h[hdr - HEAP + 0x2e]
        return es[0] if es else 0
    n = R.randrange(4); tabs = new(16); p(this + 8, dev); p(this + 0x24, R.getrandbits(32), n); p(this + 0x38, tabs)
    for i in range(4): t = new(256); [p(t + 4 * k, 0) for k in range(64)]; p(tabs + 4 * i, t); p(t + 4 * 5, chain(R.randrange(4), 0))
    for k in range(81): p(this + 0x3c + 12 * k, 0, R.getrandbits(32), R.getrandbits(16))
    p(this + 0x3c + 12 * (w * 9 + hh), chain(R.randrange(5), 1)); p(this + 0x408, chain(R.randrange(2), 1))
    for a in range(0xE000, 0xF000, 0x40): p(HEAP + a, VT)
    return bytes(h), (hdr, skip, lev, R.random() < .7, this, req)
O, C = Side(ver.ORIG, 0x5AC010), Side(ver.build('candidate.exe'), cva); assert O.glob == C.glob and len(O.calls) == len(C.calls)
names = []; pushes = [('GetHeader', 1), ('GetLevels', 3), ('Reload', 3), ('Create', 2), ('new', 1), ('GetHeader', 1), ('GetLevels', 3), ('GetHeader', 1), ('GetLevels', 3), ('ShowError', 4), ('Reload', 3), ('Create', 2)]; assert len(pushes) == len(O.calls), len(O.calls)
O.names = C.names = pushes; bad = 0
for k in range(N):
    h, par = world(random.Random(k)); a, b = O.run(h, k, par), C.run(h, k, par)
    if a != b: bad += 1; print('seed', k, 'differs:', [i for i in range(5) if a[i] != b[i]])
    if bad > 5: break
print('%d caches, %d differ; instructions run: original %d of %d, candidate %d of %d; never run: %s' % (k + 1, bad, len(O.seen), len(O.off), len(C.seen), len(C.off), ' '.join('%x' % x for x in O.off if x not in O.seen) or 'none'))
sys.exit(bad > 0)
