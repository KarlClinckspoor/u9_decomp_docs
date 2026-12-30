# The tools

This page explains how a function gets from the game program to a checked match, and then lists the scripts. Most of them are published as they were used, in [tools/](../tools): many small Python files, written while the work went on. They expect the full project around them, so read and borrow from them, but do not expect them to run as they are.

**What you need yourself:** your own copy of the game, your own copy of Visual C++ 5 with Service Pack 3, Wine (to run the compiler on Linux) and Python 3.12 or newer with the packages `capstone` (a disassembler) and `unicorn` (a processor emulator). To build the tracers and the assembly you also need the mingw compiler and assembler (`gcc-mingw-w64-i686`, `binutils-mingw-w64-i686`). The game and the compiler are not in this repository.

## From the program to a checked match

**1. A list of all functions.** One table holds the address and the size of each function, with our name and class. It is the only source for sizes. We started with the list of a decompiler (Ghidra), but it had wrong function boundaries and missed functions, so it is now only a hint. The table was corrected by following the jumps in the original code.

**2. Context for one function.** `ctx.py` collects what is known: the original instructions, who calls the function, what it calls, which global data and strings it uses, and the decompiler's guess.

**3. Writing C++.** A person or, in this project, nearly always an AI model writes a source file. It is compiled with the original compiler, through Wine.

**4. A quick look.** `quick.py` compiles one file and compares the instructions, without linking. It takes about a second. It is deliberately not allowed to declare a match, because it can't see where an address leads.

**5. The strict check.** `try.py` compiles the file, links it with everything else and compares the function byte by byte with the original. Every attempt is written to a log.

**6. What about addresses?** Our program is not laid out like the original, so the address of a function or a variable is different. This is where a checker can fool itself. Ours uses a list of names, called the *manifest*: each name has its address in the original. When an instruction contains an address, the checker looks up which name our code means and compares that with the address in the original. An address without a known name is not accepted silently.

So "matched" means: all bytes that the compiler decides are the same, and all addresses mean the same thing according to the list. It does **not** mean that we produce a complete identical `.exe`.

**7. If it does not match.** Two different questions follow:

- *Is the logic right?* `behave.py` and `equiv.py` run the original function and ours in an emulator, with the same made-up inputs. They compare the results, the writes to memory and the calls. The answer is `EQUIV` (no difference found), `DIFF`, or `UNTESTED` (the inputs did not reach enough of the code). This is a test, not a proof, and it never counts as a match.
- *Why did the compiler do something else?* That is what the tools in `tools/c2trace/` are for. The rules we learned are in [COMPILER.md](COMPILER.md).

**8. The full build.** `build.py` compiles all files, links them and checks every function again. A new match can break an old one, for example through a shared header. `progress.py` then calculates the totals, and `progress.py --check` fails if a function was lost. A group with a loss is not saved.

## `tools/`: building and checking

Tools that were only needed during the matching work, such as `pool.py`, `nearmiss.py`, `famgen.py`, `class*.py`, `bound*.py`, `uncovered.py`, `perm_parked.py` and `place.py`, are in `tools/campaign/`. They are kept to read; their paths are those of the old layout.

| Tool | What it does |
|---|---|
| `vc5.py` | Runs the compiler and the linker under Wine, and knows which file needs which options |
| `build.py` | Full build and check of everything |
| `try.py` | One file: compile, link, compare, log the attempt |
| `mcheck.py` | The checker itself: compares bytes, and addresses through the list of names |
| `objrel.py` | Finds out which symbol an instruction really refers to, from the compiled object file |
| `eh.py` | Compares the tables for exceptions |
| `diff.py` | Shows original and candidate side by side |
| `test_masking.py` | Planted errors that the checker must find (its test cases are not published) |
| `rowcheck.py` | Finds addresses in the list of names that no matched code supports |
| `gate0.py` | Rejects source that cheats, such as raw bytes or assembly inside C++ |
| `equiv.py` | Runs original and candidate in the emulator and compares the results |
| `behave.py` | The same for a single object file, without linking, with a report for each block |
| `nearmiss.py` | Names the kind of difference that is left |
| `perm.py`, `perm_parked.py` | Try many small rewrites of a source that keep its meaning |
| `ctx.py` | Collects the context of one function |
| `pool.py` | Lists open functions, sorted by how promising they are |
| `progress.py`, `pass_set.py` | Totals, and which functions were gained or lost |
| `fnindex.py` | Reads the function table |
| `bound_check.py`, `boundfix.py`, `uncovered.py` | Find wrong boundaries, and code that no entry covers |
| `classfind.py`, `classsweep.py`, `classify_free.py` | Work out which class a function belongs to, from the way it uses `this` |
| `classpack.py` | Groups open functions by class, as work packages |
| `famgen.py` | Takes one matched function and makes its near-identical relatives |
| `tumap.py`, `oaflags.py` | Guess where the original source files begin and end and their compiler options |
| `crtnames.py` | Recognises functions of the compiler's own library |
| `join.py` | Joins the files of a class where that changes no byte |
| `truncated.py`, `vftsize.py` | Find entries of the list that end too early, and tables of virtual functions that are too long |
| `asmobj.py` | Assembles the hand-written code of the software renderer for the link, and compares it with every version, also as linked |
| `deadgen.py` | Kept unused code as assembly until it was decompiled too |
| `place.py`, `extract_data.py` | Early helpers: a rough placement test, and a copy of data tables (the second is not published) |

## `tools/c2trace/`: asking the compiler

`C2.EXE` is the half of the compiler that makes machine code. These tools start the original `C2.EXE` under a small debugger of our own and write down its decisions. They contain addresses inside that program, but none of its code. Start with the question:

| Question | Tool |
|---|---|
| How far is this file from the original? | `quick.py`; `mq.py` for all functions of a file |
| The listings look the same, but are they? Which number, string or branch is wrong? | `operands.py`, `jumps.py` |
| Which entries are missing in the list of names? | `autorows.py` |
| Which saved version was the closest? | `bestof.py` |
| Do our declarations fit the functions we call? | `argcheck.py` |
| Do we have the same objects with destructors? | `ehread.py` |
| Which of my variants is best? | `ev.py`, `variants.py`, `batch.py` |
| Can a known rewrite fix it? | `respell.py` (`test_respell.py` checks the tool itself) |
| Would unused declarations in front change it? | `pads.py`, `declsweep.py` |
| Other compiler options, or another function in front? | `flagsweep.py`, `flagtest.py`, `oasweep.py`, `posweep.py` |
| Is it a real Windows import instead of a pointer? | `impsweep.py` |
| Why this register? | `ctrace.py` with `tracer.c`; `temps.py` for short-lived values |
| Why were endings joined, slots ordered or blocks moved like this? | `passes.py` with `passes/passes.c` |
| Why this order of instructions? | `sched/sched.py` with `sched/sched.c` |
| Why this order of operands? | `predictor/predict.py` with `predictor/model.py` |
| Who uses this address? Where else does this sequence occur? | `whocalls.py`, `grepasm.py` |
| Does a changed header break finished code? | `headcheck.py` |
| What do all near misses have in common? | `inventory.py`, `sortmiss.py`, `classify.py`, `side.py`, `dd.py`, `tails.py` |
| Where in `C2.EXE` is something? | `callers.py`, `show.py`, `xr.py`, `map.py` (they need your own disassembly of it) |

Helpers of the others: `rowpick.py` picks the function in an object file and its flags; `tbatch.py`, `declprom.py`, `sched/corpus.py`, `predictor/tc.sh` with `predictor/tr/mytr.c`; and a `build.sh` for each tracer.

Three of these did more than the rest to replace guessing:

- **The scheduler model** (`sched/`) calculates the order of instructions. It gave the right order for 600 of 601 traced blocks.
- **The operand predictor** (`predictor/`) says which numbers of declarations change the code, after two compiler runs instead of hundreds.
- **The decision tables** (`passes.py`) show, for example, the size the compiler estimated for an ending, next to its limit.

## `tools/campaign/`: organising many workers

Most functions were written by AI workers. Each worker had its own copy of the project, a list of functions and a limited number of strict checks. These scripts prepared the work and merged the results.

Some are described here but **not published**, because they are tied to our machine, to paid services or to packages that contained the compiler: `cycle.py`, `ci.sh`, `milestone.sh`, `sysmon.sh`, `render_sib.sh`, `render_q.sh`, `score_q.py`, `lean_agent.py`, `kimi_*.py`, `codex_*`, `run_qwen.sh` and `lane_*.sh`.

| Tool | What it does |
|---|---|
| `make_snapshot.sh`, `make_run.sh` | Freeze the project, and give each worker a copy |
| `render*.sh`, `prep_sonnet.sh` | Write the task text for a worker |
| `cand.py`, `risk.py`, `difficulty.py` | Estimate which functions a worker will probably solve |
| `area_prep.py`, `classpack_prep.py`, `dead_prep.py`, `retry_prep.py` | Cut work packages: by address, by class, unused code, second attempts |
| `night.py` | Prepares groups of twelve workers, never two on the same class |
| `cycle.py` | Takes a finished group: merges it, builds everything, stops at any loss, saves |
| `promote_class.py`, `promote_one.py`, `linkfix.py`, `restub.py`, `split_stubs.py`, `autostub.py`, `stubtypes.py` | Merge the workers' files: headers, duplicate definitions, placeholders |
| `families.py`, `families_loose.py`, `twins.py`, `twin_class.py`, `auto_twin.py`, `twin_all.sh`, `sweep*.sh` | Find functions that are copies of each other except for addresses or numbers, and solve them without a worker |
| `equiv_open.py`, `equiv_nearmiss.py`, `nearmiss_collect.py`, `nearjobs.py` | Test and sort the unfinished functions |
| `patterns.py`, `shapescan.py`, `quirk_*.py` | Look for one known cause in all near misses |
| `flag_sweep.py`, `padsweep.py`, `respell_sweep.py` | Try options, declarations or rewrites on all near misses |
| `deadfn.py` | Splits the unused code into functions and, with `apply`, writes the function list |
| `strcase.py` | Compares the order of `case`s with the order of their texts in the program |
| `progress_page.py`, `tree.py` (both in `tools/public/`) | Make the progress page and the list of source files |
| `score*.py`, `lean_agent.py`, `kimi_*.py`, `codex_*`, `run_qwen.sh`, `lane_*.sh` | Compare other AI models on the same tasks |
| `milestone.sh`, `ci.sh`, `sysmon.sh` | Save the state, watch the machine |

### Generators

Some functions are long but regular: they fill a table, save a list of fields, or run one step of a conversation. For these we wrote programs that read the original instructions and print the C++ source. `conv_gen.py` did this for the conversations, `lin_gen.py` for long functions that only store numbers and make calls, and `io_gen.py` for loading and saving. `conv_fast.py` searched for the variant that compiles to the right code.

A generated source is checked like any other. Generators that contain pieces of reconstructed game code are described here but **not published**.

## `tools/campaign/naming/`: names for functions and classes

The names were proposed by AI workers who read the finished source, and then written into it by script.

| Tool | What it does |
|---|---|
| `mkdb.py`, `mklanes.py`, `view.py` | Collect what is known about each function, cut the work into groups, show one function with its callers and strings |
| `check.py`, `harmonize.py`, `mknames.py` | Check the proposals, make them agree with each other, write one table |
| `apply.py` | Writes the names into source, headers and the list of names. It resolves clashes: base and derived class, variables with the same name, two functions with one linker symbol |
| `virt.py`, `rounds.sh`, `trial.py` | Give virtual functions their names, class by class, with a trial build each time |
| `symcheck.py` | Compares the names in the source with the list of names |

Some of the virtual functions were finished by hand, so these scripts can't repeat the whole step.

## `versions/`

`versions.py` keeps the known versions of the program apart. The comparison target is the unofficial patch 1.19f. The program sold today differs from it by about ten later edits. The script stores such a version as a list of edits, can apply them to your own copy, and checks the result with a checksum. The edit lists and the programs are not part of this repository.

## `tools/ver*.py`: several versions from one source

The source has both forms wherever two versions differ, and `ver.py` chooses the version for a build. What differs in [the versions themselves](VERSIONS.md) is a page of its own.

| Tool | What it does |
|---|---|
| `ver.py` | Chooses the version, with its program, its lists and its build folder |
| `vercompare.py` | Pairs all functions of two versions by order and content, and says for each pair whether the code, only the numbers or only the order differs |
| `verdiff.py` | Shows the instructions that differ between two original programs |
| `vermanifest.py`, `verhidden.py`, `vergaps.py` | Build an older version's function list from the newer one's, and find functions it left out |
| `verlayout.py`, `vershift.py` | Show how the fields of a class moved between two versions |
| `verfail.py` | Lists what does not match yet, with the first difference |
| `vertry.py`, `verpad.py`, `versweep.py`, `verobj.py` | Try one function or one file without linking |
| `verpredict.py`, `verregs.py`, `versched.py` | The compiler tracers from `tools/c2trace/`, for an older version |
| `verstubs.py`, `vermergerows.py` | Placeholders for a program that does not link yet; collecting the results of several workers |
| `asmobj.py`, `test_asmobj.py` | Link the hand-written assembly and compare it; the test spoils one thing at a time and expects the check to notice |
| `equiv_gettexture118.py` | The behaviour test for the last function of 1.18, from the time when its bytes still differed |

## Limits you should know

- The checker is only as good as the list of names. A wrong entry can hide a wrong address. That is why `rowcheck.py` and `test_masking.py` exist. [LESSONS.md](LESSONS.md) lists the checks that fooled us.
- The emulator tests use made-up inputs. A function can pass and still be different in a case that was never reached.
- The traces hold for one compiler version. The addresses in the C files fit only `C2.EXE` 11.00.7303.
- Much of the code is short and dense, because it was written to be used once. Paths and file names are those of our project.
