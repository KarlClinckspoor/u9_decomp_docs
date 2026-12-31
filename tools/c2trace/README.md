# c2trace: why VC5 chose a register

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

`ctrace.py 'w\FILE.cpp'` compiles a source in `w/` and prints the log (LIST, PICK and BLOCK counts); `-r` adds raw symbol bytes. `bash build.sh` rebuilds the tracer. `bin/` and `c2.lst` are not in git: copy the `BIN` folder of the compiler to `bin/`, rename `C2.EXE` to `C2R.EXE`, run `build.sh`; `c2.lst` is `objdump -d -M intel` of `C2.EXE`.

## Where it happens in C2.EXE

What the compiler does there, as rules, is in [COMPILER.md](../../docs/COMPILER.md).

| Address | What |
|---|---|
| 41B6FA, 416E6A | variables, temporaries, repeated addresses and constants are coloured one at a time, highest priority first |
| 40EE1D | the priority of a candidate |
| 41B785 | the choice of its register |
| 435C37 (`regasg.c`), 42A8AA | the second pass, for temporaries that live inside one block |
| 491120 | the rotating pointer over `eax`, `ecx`, `edx`; set back once per function at 42A90E |
| 49106C | a value left over from the function before: in the first function of a file, `[esp+n]` operands count one byte short |
