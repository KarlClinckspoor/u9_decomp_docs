# How Visual C++ 5 turns C++ into machine code

For people who have a program built with Visual C++ 5 and want to write source that compiles to the same instructions. We learned this while matching the game code of *Ultima IX* (1999). It is sorted by **what you see in the difference**, because that is where you start.

Everything here is about one version: Visual C++ 5.0 with Service Pack 3 (`CL` 11.00.7022, back end `C2.EXE` 11.00.7303), used with `/O2 /GX` unless a section says otherwise. Other service packs and Visual C++ 6 are related, but we did not test them.

## Words used here

- **Matching**: writing C++ that the old compiler turns into the same machine code as the original function. A **near miss** is a function where only a few instructions differ.
- **Front end and back end**: the compiler has two halves. `C1XX` reads the C++ and writes an intermediate form. `C2` turns that into machine code. Nearly all puzzles here are decisions of `C2`.
- **Register**: one of the processor's few fast storage places. `eax`, `ecx` and `edx` are lost at every call. `esi`, `edi`, `ebx` and `ebp` survive calls, but a function that uses them must save them first (`push`) and restore them at the end (`pop`).
- **Stack frame**: the memory a function reserves for its local variables (`sub esp,N`). A **slot** is one place in it.
- **Epilogue**: the instructions at the end that restore registers and return.
- **x87**: the floating-point unit of that time. It works on a small stack of values (`fld` loads, `fstp` stores, `fxch` swaps the top two).
- **Declaration count**: how many names the compiler has seen before your function. It really changes the code. See section E.

## How far to trust this

- **Tested** means that we compiled a small example for this page and looked at the result. Every code block below was compiled, and the text says what came out. Each result holds for that small example. In a larger function other forces can win.
- *From the project* means that the rule comes from matched functions or from watching the compiler work, and that we did not reproduce it in a small example for this page. We say so in the text or leave out the word "tested".
- Several rules replaced earlier ones that we had believed for days. The last section lists the wrong claims.

The examples are invented. None of them is code from the game.

## The order of work

1. **Is this your closest version?** Compare all saved attempts, not only the last one. More than once an older file was better, and once it was already identical.
2. **Is the logic right?** Compare branch targets, constants, the number of arguments and the `ret N` of every called function. Many "register problems" that resisted a hundred spellings were a statement inside the wrong `if`, or a wrong argument.
3. **Calling conventions** of the function and of what it calls.
4. **Neighbours and flags.** Is it the first function in the file? Was the file built with other options?
5. **Block structure**: exits, shared endings, order of the cases.
6. **Size of the stack frame**, and only then the order of the slots.
7. **Operand order**, if nothing else differs.
8. **Instruction order.**
9. **Registers**, last. Trace the compiler first, try spellings second.
10. **Stop after about ten ideas without a new cause.** One of our last functions took about 20,000 automatic variants without any gain. Watching the scheduler then showed the cause: a value was a small structure, not an integer (rule 38).

## What you see, and where to look

| In the difference | Section |
|---|---|
| Everything is shifted by one register from some point on | A, then B |
| A `push` or `lea` one place early or late after a call | B |
| Several arguments loaded in another order | B |
| One common ending where the original has copies, or the reverse | C |
| `push esi` before the first test instead of after it | C |
| Two registers swapped everywhere | A, then D |
| A value is read again from memory, or is not | D, J |
| The operands of `+`, `*`, `&`, or `[base+index]` are swapped | E |
| Same instructions, two neighbours swapped | F |
| `fld`/`fstp` instead of `mov`, an extra `fxch`, `fsubr` for `fsub` | G |
| The frame is too big or too small, or the slots are permuted | H |
| `setne`, `neg`/`sbb`, two masks, `dec`/`je` instead of `cmp` | I |
| Different loop counters, pointers instead of indexes | K |
| The vtable pointer is stored too early or too late, `mov [esp+N],esp` | L |
| A small function is called where yours is inlined | M |
| Every variable goes through memory, or strings are compared differently | J |

## A. Wrong logic that looks like a register problem

**1. Compare the branch targets.** A listing with the same instructions can still jump to different places. A comparison tool must count that as an error, not as a detail. Ours did not at first.

**2. One argument too many or too few shifts all later temporaries.** Temporaries take `eax`, `ecx`, `edx` in turn (rule 22), so one missing `push` moves everything after it. Compare the pushes with the `ret N` of the called function: `N` is the number of argument bytes it removes.

**3. A constant loaded before a branch that does not use it** usually belongs inside that branch. A `je` that jumps past an increment means that the increment is inside the `if`.

**4. Registers that look uninitialised at the start** are arguments. `ecx` alone suggests a member function (`this`) or a `__fastcall` function. `ecx` and `edx` together suggest `__fastcall` with two arguments.

**5. Look at `eax` at every `ret`.** A value left there may be the return value of a function you declared `void`.

## B. Calls and calling conventions

**6. A `__fastcall` function orders the instructions after a call differently.** The scheduler (section F) assumes that a `push` of a constant must wait two cycles after a call inside a `__fastcall` function, and one cycle elsewhere. This is visible even when the function has no arguments at all. **Tested:**

```cpp
struct Door { int v; void open(); void turn(int n); };
void a()            { Door d; d.open(); d.turn(3); }
void __fastcall b() { Door d; d.open(); d.turn(3); }
```

After the first call, `a` has `push 3` and then `lea ecx,[esp+4]`. In `b` the `lea` comes first. If a `push` is one place late in the original, try `__fastcall` on the function before anything else. In our project this was the cheapest single fix. When nothing else is ready at that moment, there is no difference.

**7. The same goes for the function you call.** A getter without arguments that is declared `__fastcall` changes the order after its call. (From the project.)

**8. Several integers that are loaded in an odd order may be one structure passed by value.** **Tested:**

```cpp
struct Size { int w, h, depth; };
void setA(int w, int h, int depth);
void setB(Size s);
extern int gw, gh, gd;
extern Size gs;
void a() { setA(gw, gh, gd); }
void b() { setB(gs); }
```

`a` loads three registers and pushes them. `b` reserves space with `sub esp,0xc` and copies the members into it. When the structure is built in the function itself, the stores can be mixed with other code, and the only trace left is the odd order.

**9. In a `__fastcall` call a structure always goes on the stack, wherever it stands in the list.** Its position still decides when it is evaluated. Try it first, then between the integers, then last. (From the project.)

**10. A chained call pushes its arguments first.** **Tested:**

```cpp
struct Lamp { void paint(int x, int y); };
Lamp *lamp();
void a() { lamp()->paint(1, 2); }
void b() { Lamp *p = lamp(); p->paint(1, 2); }
```

In `a` the two pushes come before the call of `lamp`. In `b` they come after it.

**11. Imported functions.** A function declared `__declspec(dllimport)` is called through a pointer in memory. When it is called several times, the pointer is kept in a register: `mov esi,[...]`, then `call esi`. An ordinary global function pointer is read again for each call (tested with three calls each).

**12. A tail call** (`jmp` instead of `call` and `ret`) appears when the call is the last thing and nothing has to be cleaned up. If the original has `call; ret`, something still happened after the call in the source, for example a conversion of the result. (From the project.)

## C. Endings and the layout of blocks

Three facts explain most of this section. We found them by stopping `C2` at the places where it decides.

**13. Short endings are copied.** The compiler estimates the size of the exit block. At 20 bytes or less, every `return` gets its own copy. Above that, there is one copy and the others jump to it. The estimate is 3 bytes lower than the real size when the frame needs 32-bit offsets.

**14. The first function in a file is different.** In the first function that is emitted, each access to `[esp+n]` counts one byte less. An ending of 21 bytes then falls under the limit. We **tested** this with a member function that has exception handling, four saved registers and a `ret 0x10`. As the first function in the file it had three returns and no jump to a common end. With an empty ordinary function in front of it, it had one return and two jumps. A `static` or unused `inline` function in front changed nothing. So if the original has copies of a long ending, it may have been the first function in its source file. If it shares and yours does not, put its real neighbour in front.

**15. Long equal endings are joined.** Two branches that end with the same instructions are compared backwards. The compiler adds up the sizes from the front of the common part and joins them only if the sum is more than 20. Exactly 20 is never joined. **Tested:**

```cpp
void one(int); void two(int); void end(int, int, int);
void a(int c, int x) {
    if (c) { one(x); end(1, 2, 3); end(4, 5, 6); }
    else   { two(x); end(1, 2, 3); end(4, 5, 6); }
}
int b(int c) { if (c) { one(4); return 4; } two(5); return 4; }
```

In `a` the two `end` calls exist only once, and one branch jumps to them. In `b` both short endings stay.

**16. So write what the original shows.** Copies in the original: write the ending in each branch. One ending: write it once. But a joined ending can also have been written twice. The registers decide: an ending written twice counts its variables twice (rule 21), and joining happens after registers are chosen.

**17. Saved registers and the early exit.** When a function starts with a test that returns at once, `C2` can move the pushes after the test. It does so only when the rest of the function has exactly one exit. **Tested:**

```cpp
int f(int); int g(int, int);
void a(int *p, int n) {
    if (!p) return;
    int s = f(n), t = f(s); g(s, t); g(t, n);
}
int b(int *p, int n) {
    if (!p) return 0;
    int s = f(n), t = f(s);
    if (g(s, t)) return 1;
    g(t, n); return s;
}
```

`a` tests first and pushes afterwards. `b` has a second `return` in the body and pushes at the very start. If your function pushes too early, look for a `return` that should be an `else`, a `goto`, or a helper function.

**18. `||` and two `if`s are not the same.** **Tested:**

```cpp
int a(int f) { if (f & 1) return 1; if (f & 4) return 1; return 0; }
int b(int f) { if ((f & 1) || (f & 4)) return 1; return 0; }
```

`b` becomes one `test` with 5. `a` keeps two separate checks. In larger functions, two `if`s also keep two copies of what follows them.

**19. Statements before or inside the branches.** **Tested:**

```cpp
void go(int); void rest();
void a(int c, int *p, int *m) {
    if (c) { *p = 1; *m = 2; go(c); } else { *p = 1; *m = 2; rest(); }
}
void b(int c, int *p, int *m) {
    *p = 1; *m = 2;
    if (c) go(c); else rest();
}
```

`a` tests `c` first and has the stores twice. In `b` the test is scheduled between the two stores. A `test` in the middle of stores means that the stores stood before the `if`.

**20. A block after the last `ret`** is normal for the default case of a jump table, or for a case with its own `return`. Without these, look for the same small statement in two branches: once in an inner `if` and once in the outer `else`. (From the project.)

## D. Registers

**21. How a register is chosen.** The compiler makes a list of candidates: variables, temporaries, repeated addresses and repeated constants. Each gets a priority. The highest goes first and takes the best register that is still free.

- Priority = the uses, minus the cost of being alive without being used. Each use counts 2 × N and each block that the value only passes through costs N. N is the number of different candidates used in that block (not those that are only carried through). One loop level multiplies a block by four.
- On a tie, the longer live range goes first. In practice that is often the one computed first.
- With equal scores the order of registers is `eax`, `ecx`, `edx`, `esi`, `edi`, `ebx`, `ebp`. A value that must survive a call can only use the last four.

This is read from the compiler's code and checked against its own log, not guessed from output.

**22. Short temporaries rotate.** Values that live only inside one block take `eax`, `ecx`, `edx`, `eax`, and so on. If all your temporaries are one step off from some point on, there is one temporary too many or too few before that point. Search there, not where the difference is large.

**23. The size of the gap tells you what to do.** If two variables have swapped registers and their priorities are nearly equal, a small change is enough: one more use, one use less. If the gap is large, the structure of your source is different. Do not try spellings then.

**24. Changes that add or remove a use without adding code:**

- Give a call's result a name before testing it, or test it directly.
- Repeat an expression instead of keeping it in a variable, or the reverse.
- Use a member directly instead of a local copy.
- Test a pointer a second time where it is already known to be valid.
- Write a common ending in both branches (rule 16).

**25. Changes that did nothing** to priorities in our traces: the scope of a declaration, `int` against `unsigned` for a constant, counting up or down, copies of a parameter. Saving yourself these is worth as much as a rule.

**26. A constant in a register** (0, 1 or −1 used several times) cannot be requested. It is one more candidate that wins or loses. If the original keeps a zero in `ebx` and you do not, there are too many strong candidates in your version. Removing a named variable from the hottest loop is the first thing to try.

**27. Stores that nobody reads still count.** A `done = 0;` directly after `if (done) break;` can leave no code, and still have changed the registers. (From the project.)

## E. Operand order and the declaration count

This is the strangest part of the compiler, and the one that can be predicted best.

**28. Why the operands swap.** For `p & q` the machine needs one operand in the destination register, and the compiler has to pick. It gives every operand a key and sorts by it. For a plain variable the key contains its **symbol number**: the first name declared in the file gets a low number, the next one a higher one. The higher key goes first. The order in your expression often does not matter. **Tested:**

```cpp
int g1(); int g2(); void mark();
int a() { int p, q; p = g1(); q = g2(); mark(); return p & q; }
int b() { int q, p; p = g1(); q = g2(); mark(); return p & q; }
int c() { int p, q; p = g1(); q = g2(); mark(); return q & p; }
```

`a` and `c` are the same: `mov eax,edi`, `and eax,esi`. Only `b`, where the *declarations* are swapped, starts with the other register.

**29. Globals work the same way, with one exception.** With `extern int ga; extern int gb;`, the expressions `ga & gb` and `gb & ga` both load `gb` first, the later one declared. The same holds for `|` and `*`. The sum of just two globals is different: `ga + gb` and `gb + ga` load in the order of the text. In a sum of three, declaration order was back in charge, and the first declared was added last. (All tested.)

**30. For anything more than a plain variable, unused declarations can change the code.** The key of an expression mixes the numbers of its parts with exclusive-or, a bit operation. When all numbers move up by one, the comparison between two mixed keys can turn round. **Tested:**

```cpp
void pad() {}
int f(int *p, int *q) { int a = *p + 1; int b = *q + 2; return a | b; }
```

We put unused `typedef int T0;`, `typedef int T1;` and so on between the two lines. With 2, 6, 10, 14, 18 or 22 of them the two loads changed places. With the other counts up to 22 they did not.

This is not a trick of ours: every header a 1999 source file included had the same effect. It means that a correct source can fail to match because the headers in front of it are missing.

**31. What a declaration costs** (measured by watching the symbol numbers):

| Declaration | Counts |
|---|---|
| `typedef`, `extern` variable, forward `struct X;` | 1 |
| Function prototype | 1 + number of parameters |
| `struct` that is empty or has only data | 7 |
| Each member function in it | + 1 + parameters |
| The class has virtual functions | + 1, once |
| Constructor `A();` / `A(int);` / copy constructor, when it is the only one declared | + 0 / + 1 / − 1 (it replaces generated ones) |
| Destructor (not virtual) | + 4 |
| Member function with its body in the class | + 2 + locals on top |
| `enum` | 1 + number of names |
| Each different header that is opened | 1 |
| Function definition | 2 + parameters + locals (1 less if a prototype stood before it) |
| `#define`, data members, length of names | 0 |

**32. The window at 65,536.** Only 16 bits of the key are used, and a larger number is folded: `number ^ (number >> 16)`. Above 65,535 neighbours therefore swap in pairs. **Tested** with `int p = t(); int q = t(); return p & q;`: no change with 0 to 8 typedefs, nor at five counts between 65,400 and 65,524. From 65,525 to 65,538 every second count turned the operands round. So two plain variables never react to a small number of declarations. If they are the wrong way round, change the order in which they are declared.

**33. Predict before you sweep.** Our predictor compiles a file twice, with the compiler under a debugger, and works out which declaration counts give which code. In 8 cases with 312 checks it made no mistake. Trying every count from 0 to 600 is slower, and tells you nothing about the cause.

**34. Do not rely on padding as an answer.** A match with 60,000 empty typedefs is evidence that the logic is right and the count is wrong. It does not say what the authors wrote. Note such files, and look for the real headers or neighbours when you know more.

**35. `[base+index]`.** For `*(int *)(a + b + 4)` with two integers, the first one in the text became the base (tested). A `char *` plus an integer always had the pointer as the base in our tests, whatever the parameter order. In larger functions the same key as in rule 28 decides. If it is wrong at every element, try an inline accessor, or copy the base to a local first.

## F. The order of instructions

**36. The scheduler.** After the registers are chosen, `C2` reorders the instructions inside each block, to use the two pipelines of the Pentium. The rule is short enough to calculate:

- A block ends at a jump, at a label, or after **81 instructions**. It does not end at a call.
- Priority is the longest chain of waiting time from the instruction to the end of the block. An instruction that reads memory gets 8 more, and so does a floating-point store.
- Two instructions can start per cycle. On a tie, the one that came first in the source order goes first.

Written down as a program, this rule predicted 600 of 601 traced blocks. Functions with much floating-point code are scheduled twice: before and after the registers are chosen.

**37. What follows from it.**

- A tie depends on the order before scheduling, so change the order of your statements.
- The cause can be far away. In one function a single misplaced store came from a change about fifty instructions earlier.
- In a long block, one extra instruction moves the cut after 81 and with it everything around the cut.

**38. After an `fxch`, integers wait.** While floating-point work is ready, the scheduler holds back integer instructions that follow an `fxch`. It decides by *type*: `int`, `unsigned` and pointers are held back. A 4-byte structure or union passed by value is not, although its instruction looks exactly the same. If one integer load stands a place too early or too late among floating-point code, ask whether the value was really a small structure, such as a colour. This solved a function that nothing else had solved. We could not reproduce it in a small example.

**39. Chained assignment runs backwards.** **Tested:**

```cpp
void a(int *p, int n) { p[0] = p[1] = p[2] = n; }
void b(int *p, int n) { p[0] = n; p[1] = n; p[2] = n; }
```

`a` stores `p[2]`, `p[1]`, `p[0]`. `b` stores in the order of the text.

## G. Floating point

**40. Parentheses cost nothing but can move things.** `float r = (a + b + c);` with parentheses around the *whole* expression adds an invisible copy step in the compiler. It produces no instruction, but it takes part in scheduling, so its neighbours can move by one place. This fixed several of our quaternion functions. Our small example for this page showed no difference, so do not expect it everywhere.

**41. `fld`/`fstp` against `mov`.** **Tested:**

```cpp
struct Pos {
    float x, y;
    float getX() const { return x; }
    void setX(float v) { x = v; }
};
void a(Pos *d, Pos *s) { d->x = s->x; }
void b(Pos *d, Pos *s) { d->setX(s->getX()); }
```

`a` copies the four bytes with `mov`. `b` goes through the floating-point unit. So `fld` followed directly by `fstp` points to inline getters and setters.

**42. A separate variable stops folding.** **Tested:**

```cpp
float a(float *t, float *k) { return -(*t) * *k + 1.0f; }
float b(float *t, float *k) { float q = -*t; return q * *k + 1.0f; }
```

`a` becomes `fmul`, `fsubr`: the minus is folded into the subtraction. `b` keeps `fchs`, `fmul`, `fsub`.

**43. `fild qword` with a zero upper half means `unsigned`.** **Tested:**

```cpp
float a(int n)      { return (float)n; }
float b(unsigned n) { return (float)n; }
float c(unsigned n, unsigned m) { return (float)n + (float)m; }
```

`a` loads the integer directly with `fild dword`. `b` builds a 64-bit number with a zero upper half and loads that. In `c` the first number gets `fild qword` and the second `fiadd dword`, which looks inconsistent but is correct. Without the zero it is a real `__int64`.

**44. Named locals are evaluated in the order of their declarations.** If two function results are used in one float expression, give them names in the order of the original calls. (From the project.)

**45. Adding a constant may become a subtraction.** `d + 0.5` was compiled as a subtraction of −0.5 in our test. Look at the constant in memory before you change signs in your source. In general, compare every float constant with the original: 57.29578 and 57.2957763671875 are not the same as a `double`.

**46. Constants of type `float` can be stored as integers.** Setting several `float` array elements to `10.0f` gave direct `mov` stores of the bit pattern (tested). A stored number like `0x41200000` is a `float`.

**47. An explicit cast can stop or move a store.** `(float)(a * b)` around a product, or on a function's argument, changes when the value is written. If one `fstp` is late or early, try the cast in both ways. (From the project.)

## H. The stack frame

**48. Fix the size before the order.** The size tells you how many variables overlap.

**49. Named variables at function level do not share a slot.** Unnamed temporaries do, and variables in separate blocks do. **Tested:**

```cpp
struct V {
    int a, b, c;
    V(int x, int y, int z) { a = x; b = y; c = z; }
};
void use(const V *);
void a() { use(&V(1, 2, 3)); use(&V(4, 5, 6)); }
void b() { V p(1, 2, 3); use(&p); V q(4, 5, 6); use(&q); }
void c() { { V p(1, 2, 3); use(&p); } { V q(4, 5, 6); use(&q); } }
```

`a` and `c` reserve 12 bytes, `b` reserves 24.

**50. Functions that return a structure.** For a plain structure without a constructor, the caller needed 24 bytes for two 12-byte results in our test, and still 24 for three. So the results do share a slot. The extra 12 bytes are a second copy. With a user-written constructor it was 12 bytes. If your frame is too small by exactly one structure, try returning it by value.

**51. The order of slots under `/O2`** does not follow your declarations. In our test, swapping them had no effect. Counting from the lowest address: smaller variables first; among equals, the one with more uses; then the one referenced first. Arguments are evaluated from right to left, which counts for "first". Frames of more than 0x80 bytes are sorted once more by uses divided by size. There, one variable of the wrong size moves many others.

**52. The order of slots without optimisation of locals** (`/Og-`) follows the **names**. The compiler puts names into 16 groups with `h = h*4 + (h>>4) + character`, and the group decides the position. **Tested**: renaming `a` and `b` to each other swaps the slots under `/Og-` and does nothing under `/O2`. If your slots are permuted in such a file, rename your variables.

## I. Conditions, masks and `switch`

**53. Turning a value into true or false.** **Tested:**

```cpp
int probe();
bool a(int h) { return h != 0; }
bool b(int h) { return h ? true : false; }
bool c()      { return probe() != 0; }
bool d(int x) { return !(x == 0); }
bool e(int x) { return !(char)(x == 0); }
```

| Source | Instructions |
|---|---|
| `a`, `d` | `xor eax,eax`; `test`; `setne al` |
| `b`, also `if (h) return true; return false;` | `test`; `setne al`, without the `xor` |
| `c`, a call result | `neg`; `sbb`; `neg` |
| `e` | `sete`; `neg`; `sbb`; `inc` |

**54. Two masks in a row.** **Tested:**

```cpp
int a(unsigned *p) { return (unsigned char)(*p >> 8) & 1; }
int b(unsigned *p) { if ((unsigned char)(*p >> 8) & 1) return 1; return 0; }
```

`a` has one `and` with 1. `b` keeps both: `and` with 255, then with 1. So a double mask means a narrow type and an `if`.

**55. `switch` against `if`.** **Tested:**

```cpp
void red(); void green(); void blue(); void grey();
void a(int x) { switch (x) { case 1: red(); break; case 2: green(); break;
                             case 3: blue(); break; } }
void b(int x) { if (x == 1) red(); else if (x == 2) green(); else if (x == 3) blue(); }
void c(int x) { switch (x) { case 1: red(); break; case 2: green(); break;
                             case 3: blue(); break; case 4: grey(); break; } }
```

`a` counts down: `dec`, `je`, `dec`, `je`. `b` compares: `cmp eax,1`, `cmp eax,2`. `c`, with four neighbouring cases, uses a jump table.

**56. Other shapes of `switch`** (tested). Values with gaps but in a small range get two tables: one byte per value, then the addresses. Values far apart get a tree of comparisons. Inside a case the variable is known, so `store = x;` in `case 7:` stores the constant 7.

**57. Too large a first comparison** is a hint. If the table starts at 0 but the first body belongs to 1, there was a `case 0:` that does the same as `default:`. (From the project.)

**58. The order of the cases** in the original is mostly the order in the source, but joined endings (rule 15) can hide it. When two copies are joined, the earlier one jumps to the later one. In code with exceptions, the state numbers (rule 69) give the source order too.

**59. Types of the comparison.** `jb`, `ja` mean unsigned, `jl`, `jg` mean signed. `movsx` means a signed small type. `xor eax,eax; mov ax,...` or a mask with 0xffff means an unsigned one.

## J. Compiler options, reloads and `volatile`

**60. A value is read again after a store.** Normally the compiler must assume that two pointers can point to the same place. The option `/Oa` tells it that this never happens. **Tested:**

```cpp
int a(int *p, int *q) { int s = *p; *q = 5; return s + *p; }
```

By default `*p` is read twice. With `/Oa`, or its weaker form `/Ow`, it is read once and doubled with `add eax,eax`. Across a call, `/Oa` still keeps the value. `/Ow` and the default read it again.

**61. Options belong to files, so they come in address ranges.** In our program the window library (5C5000 to 5D5640) was built with `/Oa`, and so were a few small groups outside it (surfaces, lists, streams). Of 320 matched functions in the library, 119 stop matching without it. If a group of neighbours all miss in the same way, test the options before the source.

**62. String comparison without string pooling.** `/O2` contains `/Gf`, which stores equal strings only once. We **tested** `strcmp(s, "lamp") == 0` as an intrinsic, which means that the compiler writes out the code itself. With `/O2` it is a loop over bytes. With `/Ox /Gy`, which is `/O2` without `/Gf`, it is `repz cmpsb`. Short `strcat` calls also change.

**63. `volatile` is a warning sign.** It tells the compiler to read a variable every time. It is tempting, because it adds a read or keeps a store alive. In most of our cases it only hid the real cause:

- the value was tested twice, and the second test can never be true;
- the field itself is shared and really is volatile;
- an inline getter was used;
- the file was built with other options.

Use it as a probe, then look for the cause. One claim in our notes was that a volatile value is never combined with another instruction. That was too strong: `cmp [mem],3` and `test [mem],4` still appeared in our test.

**64. The same is true for other devices**: `if (0)`, `x = x`, empty tests, a dummy function in front. One of our `if (0)` "fixes" worked only because it changed the declaration count. A good check: put 100 to 400 typedefs in front. If the match disappears, you have not found the reason.

## K. Loops

**65. Index or pointer.** Usually the compiler turns an index into a moving pointer by itself, so both spellings can give the same code. This happened in our test when the array was a parameter or a fixed global array. A difference appears when the array is reached through a global pointer. **Tested:**

```cpp
struct Cell { int id, v; };
extern Cell *cells; void use(int);
void a(int n) { for (int i = 0; i < n; i++) use(cells[i].v); }
void b(int n) { Cell *c = cells; for (int i = 0; i < n; i++, c++) use(c->v); }
```

`a` reads the pointer again on each pass and uses `[eax+esi*8+4]`. `b` reads it once, *before* the test for an empty loop, and moves it by 8.

**66. How the loop starts and ends.** **Tested:**

```cpp
void go(char);
void a(char *p) { while (*p) { go(*p); p++; } }
void b(char *p) { while (1) { if (!*p) break; go(*p); p++; } }
```

`a` is rotated: one test in front of the loop and a second at the bottom. `b` keeps the test at the top and jumps back to it. `for (;;)` with a `break` gave the same code as `a`.

**67. Narrow index types.** With an `unsigned short` index computed as `(j*n + i)*2`, the multiplication and a mask stayed inside the loop. With `int` the compiler replaced it by additions (tested). An `imul` inside a loop is therefore a hint about the type.

**68. Clearing memory.** A simple loop of zeros over a whole array and `memset` both gave `rep stosd` in our test. In larger functions the order of the set-up instructions can differ, so try both.

## L. Constructors, destructors and exceptions

**69. The exception table is a gift.** With `/GX` each function that has something to destroy gets a table. It lists every local, base class and member with a destructor, in the order of construction, and the code writes a state number each time one is made. The numbers follow the *source* order, even when the blocks were moved. If your table has one entry fewer than the original, a destructor is missing in one of your classes.

**70. Where a member is set.** **Tested:**

```cpp
struct Pump { int level; Pump(int n); virtual void run(); };
struct Fan  { int level; Fan(int n);  virtual void run(); };
Pump::Pump(int n) : level(n) {}
Fan::Fan(int n) { level = n; }
```

`Pump` stores the member and then the vtable pointer (the hidden pointer to the table of virtual functions). `Fan` does it the other way round. So a store before the vtable pointer comes from an initialiser list or a base class, and a store after it comes from the body. When such a small constructor was inlined into a `new`, both gave the same order in our test, so look at the constructor itself.

**71. A destructor that sets the vtable pointer** was written, or it was generated because a member or base needs it. If the original has no such store, declare no destructor.

**72. `mov [esp+N],esp`** belongs to an object that is passed by value and has a destructor. **Tested:**

```cpp
struct Handle { int id; Handle(const Handle &); ~Handle(); };
extern Handle g; void take(Handle h);
void a() { take(g); }
```

The code has two `push ecx` to reserve space, and stores the stack pointer in one of the two places. Without the destructor this store is not there.

**73. `throw()` can remove the exception frame.** If the original passes such objects without a frame, the copy constructor was probably declared `throw()` or was inline. (From the project. Our small example needed no frame in either form.)

**74. `return *this`** shows as `mov eax,ecx` at the very start of a small function that calls nothing (tested with an assignment operator). In a function with calls it is `mov eax,esi` at the end. Constructors return `this` in the same way.

## M. Inlining

**75. `/O2` inlines only what is marked.** Functions with `inline`, or written inside the class, are candidates. With **`/Ob2`** the compiler chooses by itself. **Tested:**

```cpp
int twice(int n) { return n * 2 + 1; }
int a(int n) { return twice(n) - 4; }
```

With `/O2`, `a` calls `twice`. With `/O2 /Ob2` the call is gone, and only `lea eax,[eax+eax-3]` is left. This also works when the small function stands *later* in the file. We believed for a long time that the game was built without `/Ob2`. It was built with it, except for the window library and probably the conversation classes.

**76. There is a budget.** Each function can take in only a certain amount of inlined code, spent in the order of the source. When it is used up, the remaining calls stay calls. If a helper is inlined at the top and called at the bottom, that is the budget. Change the sizes of the helpers above, not the call. (From the project. The depth limit is 8.)

**77. A helper with one exit leaves an extra test.** When a search function is inlined and returns 0 for "not found", the caller tests the result again. That gives a `test eax,eax` directly after `xor eax,eax`. Written out by hand, the search jumps straight to the right place (tested). So an odd second test points to an inline helper.

## N. Small things that cost us hours

**78.** An internal compiler error (C1001) discards the whole object file, not only one function. Check that a result file is new.

**79.** `long long` does not exist. The 64-bit type is `__int64`. `__thiscall` cannot be written; declare a member function.

**80.** Variables from `for (int i...)` stay visible after the loop. Two such loops in one function need `i` declared once.

**81.** The compiler is deterministic. When the same source "gave another result", our comparison tool was wrong.

## What we believed and had to take back

| We wrote | Later we found |
|---|---|
| The compiler never joins equal endings | It does, above 20 bytes (rule 15) |
| Two plain variables never swap with the declaration count | Only below 65,536 (rule 32) |
| Temporaries never share a slot | Those made by a constructor do (rule 49) |
| Results returned by value do not share a slot | They do. The extra space is a second copy (rule 50, found while writing this page) |
| Nothing in the source changes `[base+index]` | Several spellings do (rule 35) |
| A volatile read is never folded | Comparisons still are (rule 63) |
| The game was built without `/Ob2` | It was built with it (rule 75) |
| `if (0)` blocks are often needed | Nearly all only moved the declaration count (rule 64). One stays: it stands for code that the compiler threw away |

The last function of version 1.18 had the right instructions and the wrong registers in one block. Its cause is a rule of its own:

**A constant without a register of its own is cut into pieces.** When 0 is used often, the compiler treats it like a variable. If no register is free for the whole function, it is cut. The allocator walks through the blocks with a list of free registers and cuts just before the use where the list becomes empty; then the list starts again without the registers that are taken *at that place*. So a piece can get a register such as `edi` only if the variable that held `edi` has ended before the piece's first use, and the constant is not used between those two points. A comparison of a loaded value with 0 (`while (p)`) is such a use, however it is written. A comparison of the result of a call or of a calculation is not. An outside solver traced this. We checked only the last statement, about calls and calculations, ourselves.

**How `if` tests nest can decide a register, even when no instruction changes.** The walk follows the order of the code and the jumps between the blocks. `if (!e) { search } if (!e) { create }` and `if (!e) { search; if (!e) { create } }` give the same instructions in that function (GetTexture of 1.18), but only the first gives the original registers. So when only registers differ, also try the nesting of tests far from the difference. This one we checked in the whole program.

Many places still use `volatile`, and for most we do not know what stood there in 1999 ([code review, 8.1](CODE_REVIEW.md)).

## How we found this out

At first by comparing: thousands of matched functions, each with a note about what fixed it. That gives good hints and some false rules, because a change can work for another reason than you think.

Later by watching. `CL` has an option `/B2` that names another program to use as the back end. Ours starts the real `C2.EXE` under a small debugger, writes down each decision and changes nothing. Most of the exact numbers on this page come from there: the limit of 20 bytes, the 81 instructions, the key of an operand. The tools are described in [TOOLING.md](TOOLING.md), and the story of the last functions in [STORY.md](STORY.md).

If you take one thing from this page: when ten sensible changes do not help, stop changing the source and look at why the compiler decided as it did.
