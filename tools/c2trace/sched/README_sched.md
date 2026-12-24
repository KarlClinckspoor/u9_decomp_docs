# sched.py: the instruction scheduler of C2.EXE (VC5 SP3, 11.00.7303)

    uv run python sched.py HEX FILE.cpp [--at OFF,..] [--all] [--post|--pre] [--score] [--prove] [--log BASE]

Run from a run folder, like quick.py. Offsets are those of OUR function. `corpus.py HEX..` scores the rule on matched functions.
`build.sh` makes sched.exe and sched.dll (mingw); keep both beside sched.py. The tracer runs the unchanged c2trace/bin/C2R.EXE
and sets breakpoints in memory only.

## The rule
Two runs per function (driver 40D9BE): "before register allocation" (mode 1, call 4535DC, only fp-heavy blocks, 462552) and
"after" (mode 0, call 45373B, always). The fxch are inserted between the two (46333C).

1. Blocks (430162): cut at jumps and labels (a call does not cut), and after 81 instructions. Pseudo instructions count.
2. Dependencies (431EC0) carry a latency (432385): table 4922C8, 12 bytes per opcode: latency, cycles busy, pairing class; +1 when
   the result is used as an address, +1 for fst/fstp of an add/mul result; 0 for flags, memory order, calls. fadd/fmul 3,
   imul 10 (blocks pipe 0 for 10 cycles), fcomp -> fnstsw 4.
3. height (430B4C) = 1 + max(latency + height of the user).
   priority = height + 8 if it reads memory (mode 1: + 4) + 8 if it is an fp store (mode 0 only).
4. Each cycle has two slots (43179A). The ready list (43170C) is sorted by priority; a TIE goes to the instruction that came
   first before scheduling (sequence number, node+36h). The first candidate that passes the checks is taken:
   operand ready (431860), unit free / U-V pairing (431A3B, 431C72), stack pointer change soon (431B0C),
   after fxch no integer instruction while an fp one can go (431B6A, mode 0).
   A low-priority instruction therefore drops into any gap in which nothing better is ready.
5. Mode 1: when the fp stack is nearly full all priorities become 0, i.e. source order (431985).

## The "fp copy" node (opcode 138h)
It emits no code but takes a place in the graph. Parentheses around a whole fp expression can create one, and
it moves the readiness of what follows by a few cycles. It shows as "(fp copy, no code)". Levers seen in 50C560:
`float r = (a + b + c);` / `((b - a) * t) + a` / `atan2((d.y * 1.0f), d.x)`.

## What to do with an order-only difference
1. sched.py --at OFF --all: find the cycle where ours picks the wrong instruction and read why the other one lost.
2. TIE: change the order before scheduling (statement or operand order). If nothing moved in the block, the order comes from an
   earlier phase (e.g. reload order of the allocator): not a scheduler problem.
3. Operand not ready, or too early: add/remove an fp copy (parentheses, one named float more or less), another latency.
4. Very different priorities: a dependency is missing or extra (alias, volatile, call), or the block is cut elsewhere.

## Limits of the model behind --score
The printed choices are what C2 really did. Only --score uses the model; the known misses are in fp blocks (fp copies near fxch,
some depth limits) and an occasional low-priority node late in a block.
