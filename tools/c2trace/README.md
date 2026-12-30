# c2trace: why VC5 chose a register (2026-12-13)

## Which tool for which question (2026-12-23)
Run everything from a `match_eval_*` folder with `uv run python ../c2trace/TOOL`, unless the line says otherwise. Each tool prints its usage
from its first lines. Paths in the older notes below are those of the old layout: `match/` is now `tools/`, `model_eval/` is `tools/campaign/`. `lin_try.sh`, `prom.sh`, `old/` and `notes/` are not published. None of them gives a PASS: that is `try.py` only.

| Question | Tool |
|---|---|
| **Comparing** | |
| How far is this file from the original? | `quick.py HEX FILE.cpp` (`--ours`: both listings) |
| 0 differences, is it really the same? Which number, literal, branch or switch entry is wrong? | `operands.py HEX FILE.cpp` (also inside quick.py and mq.py); `--all` lists what every symbol stands for |
| All functions of a file at once? | `mq.py FILE.cpp` (`--show HEX`, `--rows OUT.tsv`; names what it skips) |
| Which rows are missing? | `autorows.py HEX FILE.cpp` |
| Which saved version is closest? | `bestof.py HEX` |
| Do our declarations fit the callees? | `argcheck.py HEX FILE.cpp` |
| Same locals and bases with destructors? | `ehread.py HEX:SIZE FILE.cpp` |
| Does it behave the same? | `../behave.py HEX FILE.cpp` (rows and `operands.py` first: a wrong row gives a false DIFF) |
| **Trying source forms** | |
| Which of my variants is best? | `ev.py` (`ev(..)` one compile each, `bodies(..)` all in one compile, or a text file of variants; `calls=True` shows what is inlined) |
| The known respellings, automatically? | `respell.py HEX FILE.cpp` |
| Do unused typedefs in front help? | `pads.py HEX FILE.cpp` (predicts, then compiles one per class); `mq.py FILE.cpp --pad 0-600:8` (whole file, plain sweep) |
| Other compiler flags? | `flagsweep.py`; for functions that already match `flagtest.py` |
| **Why the compiler did it** | |
| Registers: priority, who came first | `ctrace.py 'w\FILE.cpp'` (run in c2trace/, source in w/) |
| Registers of pieces, `mov [mem]` and push temporaries | `passes.py split FILE.cpp --func HEX` |
| Equal priorities, two loads swapped: candidate numbers | `passes.py numbers ..` |
| Stack slots | `passes.py slots ..` |
| Two equal endings merged or not (limit: 20 bytes) | `passes.py merge ..` |
| Order of the blocks, common end in the middle | `passes.py layout ..` |
| Order of instructions | `sched/sched.py HEX FILE.cpp` (sched/README_sched.md) |
| Order of operands, `[base+index]` | `predictor/predict.py FILE.cpp --func NAME -v` (it names the comparisons that flip; `-v` lists all comparisons with their formulas) |
| **Looking around** | |
| Who calls or mentions an address, and in which shapes? | `whocalls.py HEX` (`--ctx N`, `--shape`) |
| Which original functions contain this instruction sequence? | `grepasm.py` |
| Does a changed shared header change finished code? | `headcheck.py NAME.h NEW.h` (`--list`: only the users) |
| Inside C2.EXE itself | `callers.py`, `show.py`, `xr.py` (read c2.lst) |
| **All near misses together** (run in c2trace/) | `inventory.py`, `sortmiss.py`, then `classify.py`, `jumps.py`, `side.py`, `dd.py`, `declsweep.py`, `oasweep.py`, `tails.py` |

- `passes.py` builds `passes/passes.exe` from `passes/passes.c` by itself; it needs no copy of the compiler folder (CL option `/B2`).
- Reading `operands.py`: BYTES, CONST, BRANCH, TABLE and SPLIT are faults although the text shows no difference. NAME and SAME are notes.
  Before 2026-12-23 quick.py called these files IDENTICAL: numbers from 0x400000 to 0xffffff and literals without a row print as `X`.
- In `slots` the class weight is the sum of its members; frames over 0x80 bytes are sorted by density, so one wrong size moves others.

Runs the real back end (C2.EXE 11.00.7303, SP3) under a small debugger (tracer.c, installed as bin/C2.EXE; the real one is bin/C2R.EXE) and logs every decision.

- `uv run python ctrace.py 'w\FILE.cpp'` : compile and print the log (LIST, PICK, and BLOCK counts). The source must be in w/. `-r` adds raw symbol bytes.
- `respell.py HEX FILE` : tries the known source spellings on one near miss (free, about 1 min); `test_respell.py` calibrates it (6 of 6 planted, 2026-12-22); `../model_eval/respell_sweep.py` runs it over all saved near misses.
- `bestof.py HEX [--write]` : closest of all saved versions, and the rows an identical one lacks. `argcheck.py HEX FILE` : declarations against what the callee really takes (also in quick.py; warns on 1.9 % of 6,000 posted declarations).
- `../model_eval/patterns.py` : open near misses grouped by hint, whole classes together, for `night.py --idiom`.
- `uv run python variants.py HEX:SIZE FILE.cpp ...` : loose difference count against the original (not a PASS; always finish with lin_try.sh / try.py).
- `batch.py` run(HEX:SIZE, BASE, [(name, [(old, new), ...])]) : many source edits, difference count and pick order per edit. Examples in old/.
- `bash build.sh` rebuilds the tracer. bin/ and c2.lst are not in git: copy toolchain/msvc5-sp3/BIN to bin/, rename C2.EXE to C2R.EXE, run build.sh; c2.lst is `objdump -d -M intel` of C2.EXE.

## The rules (read from the code of C2, checked with the log)
1. Variables, temporaries, repeated addresses and repeated CONSTANTS are all candidates ("lr"). They are coloured one at a time, highest priority first (0x41b6fa, 0x416e6a).
2. priority = sum over blocks that use it of (loop weight x N x 2 per use) - sum over blocks where it is live but unused of (loop weight x N). N = candidates (and fixed registers) used in that block; weight x4 in one loop (0x40ee1d). Checked by hand on 4F3120: 186 - 110 = 76.
3. Equal priority: the one with the longer live range first ("tie" in the log). In practice: first computed, first served.
4. Register for the chosen variable (0x41b785): lowest score among the allowed ones; score = what other candidates want it - what this one wants. Equal score: eax, ecx, edx, esi, edi, ebx, ebp. Live across a call: only esi, edi, ebx, ebp.

## What it means for a near-miss
- Swapped pair with EQUAL prio: change which is computed first. Declaration order does nothing. An inline accessor in a compare (`q->get24() > q->m_20`) changes the order of the two addresses (solved 535360).
- Swapped pair with a small gap: add or remove one use, or one candidate in a block where only one of them is used.
- Big gap: the source is different in structure. Do not try spellings.
- Not changing the priorities (tested): loop spelling (up/down, start, pointer or index), int/unsigned/short constants, scope and place of declarations, copies of a parameter, `= h` where h is known to be 0.
- Operand order in [a+b], instruction scheduling and stack slot order have tools of their own: `predictor/`, `sched/`, `passes.py slots`.

## Results
535360 PASS (was score 28). 4F3120 39 -> 29 (second variable for the reserved words; needs h (72) ahead of f (76)). 535500: gap 292 / 280. 4EBC20: gap 126 / 8, structural.

## Local temporaries (regasg.c, 0x435c37)

Short-lived temporaries inside one block are assigned in a second, forward pass (0x42a8aa) with a
rotating pointer (ds:0x491120) over eax -> ecx -> edx. The next free one is taken and the pointer
moves on. It is reset once per function (0x42a90e). A temp with a preferred register (`*` in the log)
does not move the pointer. If none of the three is free: eax ecx edx esi edi ebx ebp (`!`).
So when one temp is "rotated", an EARLIER temp is extra or missing in our source.

## Laws found on real functions

- **Shared ending**: identical duplicated tails with identical registers in the original can be ONE ending in the source (if/else, then a single call), which the compiler duplicated after register assignment, but only in the cases of rule 16 in COMPILER.md; mostly the ending was written in each branch.
- **Windows imports**: a call through a hand-made pointer (`g_ShowCursor`) is not the same as a real
  `__declspec(dllimport)` function: the import is loaded later and colours differently (584780).
- **Named call result**: `int w = f(..); s.b = 0x80 - w / 2;` differs from the one-line form (420350).
- **Initialiser list or body, and their order**, decides which parameter is loaded first (41EAD0).
- An inline accessor in a compare changes the order of two field addresses (535360).
- `b = c ? true : false` gives `test; setne` without `xor`.
- No effect on priorities: loop spelling, int/unsigned/short constants, declaration order, parameter copies.

## Tools for all near misses

`inventory.py` + `sortmiss.py 120` (sorted list of near misses), `dd.py HEX` (differences), `temps.py HEX`
(temp sequence), `tbatch.py` (try source variants), `tails.py` (shared endings), `impsweep.py` (imports),
`prom.sh FOLDER HEX` (promote, undoes itself on failure; V=1 shows why).

## What stands in front of a function (2026-12-14; full report: notes/vc5_deep_dive_2026-12-14.md)

Two separate effects. Checked on our functions where it says so.

1. **First emitted function of a file** (report Q1; CHECKED: 420480, 5ECA90, 5949B0 become identical with a pad).
   C2 counts `[esp+n]` operands 1 byte short in the first function (stale 0x49106c), so return tails of 21 bytes
   are duplicated there and only there (normal limit 20 under /O2). Test files start with `void zpad(){}`,
   unless the target was first in its original file.
2. **Number of names declared before it** (report Q4; CHECKED, but the report's "period 4, try 1-3 typedefs" is
   too narrow). Order of or/add/and/xor operands, temps and scheduling follow a hash of symbol numbers under /Og.
   Measured on 53F260 and 412840: the result changes every 8 typedefs, cycle 16 and at least 24; 523CD0 needs 14 or more.
   `typedef int zdN;` is 1 name, `void zdN(int);` is 2. The predictor (`pads.py`) has replaced searching.

## Other rules from the report

- **Scheduling ties keep source (IL) order** (Q2). A swapped pair means other dependencies: value read again
  later, base pointer from a stack slot or a register. 
- **/Ow = /Oa, but calls may change memory** (Q3). 5D2130 matches with /Oa and not /Ow, so the region is /Oa.
- **[base+index]**: the pointer is the base; with two integers the left operand of `+` is (Q4).
- **Double mask** `and 0FFh ; and 1` = `if ((u8)(x >> 8) & 1) return 1; return 0;` (Q5; CHECKED: 448650 identical).
- **`mov al,1 ; test al,dl`** = the 1 is shared with a byte store of 1 to the same object in that block (Q5).
  5CB7E0 has no such store; see the rules from the puzzle answers below.
- **Stack slots** (Q6): smallest size first, then most references, then first reference (arguments right to left).
  Declaration order never matters.

## /Oa region

The UI library (0x5C5000-0x5D5640) was built with `/Oa`: 5C8A60, 5C9120, 5D1960, 5D2130 become identical
(5D2130 only with /Oa, not /Ow), its matched neighbours still match, 0x5C10F0-0x5C2930 does not. Put
`// vc5flags: /Oa` in the first line. `flagsweep.py` tries options on all near misses, `flagtest.py` tests
which matched functions an option would break.

## Report part 2 (Q7, hidden behaviours): status

- CHECKED: the VC5 linker keeps the function order of each .obj (candidate.map against our source), so emission order,
  literal order and float pools can be read from the exe.
- CORRECTION: switches do get a byte index table (406BF0: `mov dl,[eax+T] ; jmp [edx*4+J]`), for sparse cases in a range.
- Wanted from the proposed tools: context search (have it: `declsweep.py`, range 0-64 and not 0-3), EH map reader, near-miss
  classifier with these rules. Layout mapper: useful to find which functions share compiler options (/Oa).
- `+c` on a float is stored as `-c` and uses fsub: a negative constant in the pool can be a `+` in the source.
- Vtable rows that are too long hide the float constants after them: `model_eval/vftsize.py --fix` (51 rows fixed).

## Hidden difference: jump targets

The loose comparison (variants.py, dd.py) does not show WHERE a jump goes. `jumps.py` lists near misses whose branches go to
another place: that is a wrong `if` scope in our source, not a compiler effect (5E15F0 was one).

## Rules from the puzzle answers (2026-12-14; report `notes/vc5_deep_dive_2026-12-14.md`, all checked in the real build)
- A register constant that is never stored can be the **return value** of the path that skips the rest (`mov al,1 ; test al,dl ; je ret` = `if (f & 1) return base(..); return 1;` with a bool/char return type). Check eax/al at every `ret` (5CB7E0).
- `r /= 8 - (p & 3)` emits the constant before the `and`; `return x / (8 - (p & 3))` emits it after (494A50).
- Scheduler: priority = height (longest latency path to the end of the block), ties by IL order. Swapped neighbours with equal height: change the source shape. Height differing by one: a dependency is missing or extra (volatile, aliasing, value read again). 5DD8C0: volatile stores to +8 and +0xC.
- Writing the vtable store by hand puts it at its source position; a real constructor puts it first. Put it first (5DD8C0).
- An inline helper `if (a[i].off) return base + a[i].off; return 0;` differs from `int o = a[i].off; return o ? base + o : 0;` (53F140).
- Rectangle code of the UI library: order `x1, y0, y1, x0` (5CAFA0, 5C5330). Keep `n` and write `n - 1` three times instead of naming `lim = n - 1` (5C5330).

## Exception map and classifier (2026-12-14)
- `ehread.py HEX:SIZE SRC.cpp`: locals/bases with destructors, in the order they are built, original next to ours; `--scan` checks all near misses. Solved 4EBC20 (a base class needed a destructor) and 408780 (two members belonged to the base class).
- `classify.py`: after `inventory.py` and `sortmiss.py 250`, writes `w/classes.tsv`: which rule each near miss points to.
- **Frame larger than ours** = a helper returns its struct by value (`Pos3 f();`, not `f(Pos3 *)`): which temporaries share a stack slot is in rules 49 and 50 of COMPILER.md (407040).
- Two sibling states in the map (1 -> 0 and 2 -> 0) = two objects that are not alive together.
- `-t * k` is folded to `-(t * k)`; `q = -t; q * k` (or an inline helper with a const reference) keeps the original order (5E63F0).
