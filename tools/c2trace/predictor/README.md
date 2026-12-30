# VC5 operand-order predictor

Predicts, from two traced compiles, how a function's code changes when K declarations are added before it,
for every K in a range. Use it instead of sweeping pad counts.

## Setup (once)
- wine with a 32-bit prefix that already runs CL.EXE.
- VC5BIN = the folder with CL.EXE, C1.DLL, C1XX.DLL, C2.EXE, MSPDB50.DLL (default: `toolchain/msvc5-sp3/BIN` in the project's main folder).
- Build the C2 stand-in (our own small debugger; it runs the real C2.EXE and logs breakpoints):
      i686-w64-mingw32-gcc -O2 -o tr/mytr.exe tr/mytr.c
  
## Use
    VC5BIN=/path/to/bin python3 predict.py FILE.cpp [--func NAME] [--range 0-600] \
        [--pad 'typedef int Tp#;'] [--at 3] [--keep DIR] [--check N --mk path/mk.sh] [-v]

- FILE.cpp: line 1 may carry `// vc5flags: ...`. Remove existing pad lines first: K counts pads added to the file as given.
- --pad: the line inserted K times (# is replaced by the index). --at: insert before this line (default 3).
- Output: classes of K. Same class = same compare results inside C2 = same code. Compile one "try K=" per class.
  For each class it lists which key comparison flips and the formulas (e.g. `1|0^s1ab vs 1|135^s1a7`).
- --func: only the comparisons C2 makes while compiling that function (for files with several functions).
- --check N --mk mk.sh: also compiles every class edge plus N random K values and reports agreement.
- Different classes can still give the same code (a comparison that flips but does not change the output).

## Mechanism (C2.EXE 11.00.7303)
key = rank<<16 | hash16, operands sorted by key descending (comparator 0x408d58; list sort 0x40922a; binary swap 0x465eed).
hash16: variable or `this` leaf = its C1 symbol number; memory load = disp ^ opcode ^ hash(address);
n-ary node = opcode ^ XOR(children); constant = value; CSE temp = key of its defining expression.
The highest key becomes the base register / the two-address destination.

## Declaration costs (symbol numbers per declaration before the function)
typedef, extern variable, global, `struct S;` 1 each; function prototype 1 + params; empty struct or data-only struct 7;
+1 + params per member function, +1 once if the class has virtual functions (constructors and destructors differ: rule 31 in COMPILER.md); enum 1 + enumerators; #define, struct data members, name length 0.
Each distinct #include'd header before the function +1 (measured: nothing more on returning to the .cpp).

model.py: the empirical unit-cost table and a no-compile probe set (`python3 model.py probe`, `python3 model.py units FILE [LINE]`).
