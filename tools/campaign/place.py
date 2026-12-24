#!/usr/bin/env python3
"""place.py — Extract matched .obj function bytes and overlay at original u9.exe VAs.
Diagnostic only, NOT a proof: it compares UNRELOCATED .obj bytes with the original, so only functions
without relocations can count as "exact", and near-matches are overlaid too (placed_u9.exe is not a
working binary). The byte-match verdict is mcheck.py's (masked, symbol-resolved compare).

Usage: uv run python place.py [obj_dir] [u9.exe] [manifest.tsv]
Output: placed_u9.exe — binary with matched sections replaced by our code
"""

import struct, subprocess, sys, os, re

def extract_func_bytes(objpath):
    """Extract function bytes from .obj file using objdump -d.
    Returns dict of {mangled_name: (bytes, size)}."""
    funcs = {}
    # Get symbol list to find function names and sizes
    result = subprocess.run(['objdump', '-t', objpath],
                          capture_output=True, text=True)
    syms = []
    for line in result.stdout.split('\n'):
        # [  7](sec  2)(fl 0x00)(ty   20)(scl   2) (nx 0) 0x00000000 ?name...
        m = re.search(r'\(scl\s+2\).*\s+0x00000000\s+(\?\S+)', line)
        if m:
            syms.append(m.group(1))
    
    if not syms:
        # Try without ? prefix (C symbols)
        for line in result.stdout.split('\n'):
            m = re.search(r'\(scl\s+2\).*\s+0x00000000\s+(_\S+)', line)
            if m:
                syms.append(m.group(1))
    
    if not syms:
        return funcs
    
    # Get disassembly to extract bytes
    result = subprocess.run(['objdump', '-d', '-M', 'intel', objpath],
                          capture_output=True, text=True)
    current_sym = None
    current_bytes = b''
    
    for line in result.stdout.split('\n'):
        # Symbol start: 00000000 <name>:
        m = re.match(r'^[0-9a-f]+\s+<(.+)>:\s*$', line)
        if m:
            if current_sym and current_bytes:
                # Strip trailing nop padding (0x90)
                while current_bytes and current_bytes[-1] == 0x90:
                    current_bytes = current_bytes[:-1]
                funcs[current_sym] = current_bytes
            current_sym = m.group(1)
            current_bytes = b''
            continue
        
        # Instruction line: "   0: 8b 41 04           mov    eax,..."
        m = re.match(r'^\s+[0-9a-f]+:\s+((?:[0-9a-f]{2}\s)+)', line)
        if m and current_sym:
            hex_str = m.group(1).strip()
            for h in hex_str.split():
                current_bytes += bytes([int(h, 16)])
    
    # Last function
    if current_sym and current_bytes:
        while current_bytes and current_bytes[-1] == 0x90:
            current_bytes = current_bytes[:-1]
        funcs[current_sym] = current_bytes
    
    return funcs


def main():
    obj_dir = sys.argv[1] if len(sys.argv) > 1 else 'obj'
    u9_path = sys.argv[2] if len(sys.argv) > 2 else '../u9.exe'
    manifest_path = sys.argv[3] if len(sys.argv) > 3 else 'manifest.tsv'
    
    with open(u9_path, 'rb') as f:
        orig = bytearray(f.read())
    
    # Load manifest
    rows = []
    with open(manifest_path) as f:
        for line in f:
            if line.startswith('#') or not line.strip(): continue
            parts = line.strip().split('\t')
            if len(parts) >= 5 and parts[0] == 'func':
                rows.append({
                    'name': parts[1], 'va': int(parts[2], 16),
                    'size': int(parts[3]), 'cand': parts[4]
                })
    
    # Scan all .obj files
    import glob
    obj_files = sorted(glob.glob(os.path.join(obj_dir, '*.obj')))
    
    all_funcs = {}
    for objpath in obj_files:
        funcs = extract_func_bytes(objpath)
        all_funcs.update(funcs)
    
    # Match manifest entries to extracted functions
    placed = 0
    matched_bytes = 0
    exact = 0
    near = 0
    
    for row in rows:
        va = row['va']
        size = row['size']
        cand = row['cand']
        off = va - 0x400C00
        
        # Find matching symbol (cand is a substring of the mangled name)
        found_bytes = None
        found_name = None
        for sym, fb in all_funcs.items():
            if cand in sym:
                found_bytes = fb
                found_name = sym
                break
        
        if not found_bytes:
            continue
        
        if len(found_bytes) < size:
            continue
        
        our_bytes = found_bytes[:size]
        orig_bytes = bytes(orig[off:off+size])
        
        if our_bytes == orig_bytes:
            # Already byte-identical — count as match
            exact += 1
            placed += 1
            matched_bytes += size
        else:
            # Near-match — overlay with our bytes (diff)
            orig[off:off+len(our_bytes)] = our_bytes
            near += 1
            placed += 1
            matched_bytes += len(our_bytes)
    
    out_path = 'placed_u9.exe'
    with open(out_path, 'wb') as f:
        f.write(orig)
    
    total_funcs = len(rows)
    print(f"Placed: {placed}/{total_funcs} functions ({matched_bytes} bytes)")
    print(f"  Exact byte-match: {exact}")
    print(f"  Near-match (overlay): {near}")
    print(f"  Not found in objs: {total_funcs - placed}")
    print(f"Output: {out_path} ({len(orig)} bytes)")
    
    if exact > 0:
        print(f"\n{exact} functions have unrelocated .obj bytes equal to the original at their VA "
              "(diagnostic only; mcheck.py is the verdict).")

if __name__ == '__main__':
    main()