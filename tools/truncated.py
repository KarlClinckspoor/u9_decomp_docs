"""truncated.py: matched functions whose checked size stops before the function's real end (2026-12-22: 6434F0 was matched over 52 of 86 bytes).
Follows the code from the start (jumps, fall-through, jump tables skipped) and reports every row where reachable code lies past start+size,
unless that place is the start of another indexed function (tail jump / shared funclet)."""
import os, re, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(H, 'tools'))
import mcheck, capstone
from capstone.x86 import X86_OP_IMM
I = mcheck.sections(mcheck.ORIG); T = mcheck.read_bytes(mcheck.ORIG, I, 0x401000, 0x33ea00); md = capstone.Cs(3, 4); md.detail = True
starts = {int(l[:8], 16) for l in open(os.path.join(H, 'config', 'functions.tsv')) if re.match(r'00[0-9A-Fa-f]{6}\t', l)}
rows = {}
for l in open(os.path.join(H, 'config', 'manifest.tsv')):
    c = l.rstrip('\n').split('\t')
    if c[0] == 'func': rows[int(c[2], 16)] = (int(c[3]), c[4])
bad = 0
for va, (size, nm) in sorted(rows.items()):
    if va >= 0x740000 or not size: continue
    end = va + size; todo = [va]; seen = set(); past = []
    while todo:
        a = todo.pop(); fall = False
        while a not in seen:
            if a >= end or a < va:
                if a >= end and (a not in starts or fall): past.append(a)      # fall: runs on into the next 'function' (a wrong index row)
                break
            seen.add(a); i = next(md.disasm(T[a - 0x401000:a - 0x401000 + 16], a), None)
            if not i: break
            if i.mnemonic[0] == 'j' or i.mnemonic.startswith('loop'):
                if i.operands[0].type == X86_OP_IMM: 
                    t = i.operands[0].imm
                    if i.mnemonic != 'jmp' or va <= t < end + 0x400: todo.append(t)
                if i.mnemonic == 'jmp': break
            if i.mnemonic.startswith('ret') or i.mnemonic == 'int3': break
            a += i.size; fall = i.mnemonic != 'call'      # after a call: it may not return
    if past: bad += 1; print('%08X %5d B, code continues at %s  %s' % (va, size, ' '.join('%X' % x for x in sorted(set(past))[:4]), nm[:60]))
print(len(rows), 'matched rows,', bad, 'suspicious')
