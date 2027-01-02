# Ultima IX, decompiled

*Ultima IX: Ascension* (Origin Systems, 1999), turned back into C++ source that the original compiler, Microsoft Visual C++ 5, compiles to the same machine code as the shipped `u9.exe`. Since 28 December 2026 this holds for every version of the program we have, from 1.03 to 1.19f, without exception; since 1 January 2027 also for the Japanese one.

**This repository tells how it was done, what we learned and which tools we used. The source code is in a repository of its own, [u9_decomp](https://github.com/KarlClinckspoor/u9_decomp), with the Linux port and the [downloads](https://github.com/KarlClinckspoor/u9_decomp/releases) for players. Neither repository contains any part of the game itself.**

![Matched functions over time, and the share of the game code matched from C++](docs/img/progress.svg)

## Where it stands (1 January 2027)

### All versions

One source tree builds every version; a switch chooses which.

| Version | Built |
|---|---|
| 1.03 | 2 November 1999 |
| 1.05 | 20 November 1999 |
| 1.07 | 18 December 1999 |
| 1.18 | 24 January 2000 |
| 1.19f (unofficial patch) | 31 January 2000 |
| GOG | 1.19f, edited later |
| Japanese | made from 1.18, date not kept |

All of them are identical to the original; [the page on the versions](docs/VERSIONS.md) has the numbers. For the GOG version this holds after applying the list of edits.

The last function, a texture lookup of version 1.18, followed on 28 December 2026. [The story](docs/STORY.md) tells how.

[How the program changed from version to version](docs/VERSIONS.md) tells what the programmers repaired.

The numbers of functions on these pages differ because they count different things: 10,110 C++ functions and 289 in assembly in the function list, 10,031 of all these with a name, 10,147 functions and data tables that the checker compares, 10,034 functions of the clang build.

### Version 1.19f in detail

| Part of the program | Bytes | Matched |
|---|---:|---:|
| C++ code the game uses | 2,651,362 | 100 % |
| C++ code the game never uses | 160,408 | 100 % |
| Hand-written assembly (mostly the software renderer) | 274,317 | 100 % |
| Switch tables and import stubs between the functions | 39,968 | 100 % |
| **All game code** | **3,126,055** | **100 %** |

![Map of all functions: one tile per function, coloured by category](docs/img/functions.svg)

**What "matched" means.** Every function is compiled with the 1997 compiler and compared with the original, byte by byte. Addresses of other functions and of data are checked against a list of names, because our program is not laid out like the original. So this is a proof
for each function, not a complete rebuilt `u9.exe`. The C++ and C run-time libraries are not part of the goal. A match also doesn't prove that the source looks like the authors' source: most names are ours, and a few functions need odd-looking code that nobody would write on
purpose.

**Which version.** The main target is the unofficial patch 1.19f from January 2000. The pages below describe that version unless they say otherwise. The program GOG sells today is 1.19f plus about ten later edits, which are kept as a separate variant.

### Running it

Our source can also be compiled by a modern compiler, clang. The result, `u9_clang.exe`, is the original program with 9,566 of its 10,034 functions replaced by new ones. It runs on Linux without Wine, with a new OpenGL renderer, in Wine, and on Windows, where it was tried only briefly so far. A menu in the game switches corrections of old faults on and off ([list](docs/CODE_REVIEW.md#corrected-by-switches)), and changes keys and settings. A script went through the whole story to the good ending, in the original and in this program, with the same result. [The Linux port](docs/LINUX_PORT.md) tells more, also what is not tested. **[Download it](https://github.com/KarlClinckspoor/u9_decomp/releases)** as a patch: it needs your own copy of the game, either the program from GOG or the unofficial 1.19f, and contains nothing else of it. The Windows version is a beta.

## What to read

| | |
|---|---|
| [The story](docs/STORY.md) | from the first matched function to the last ones, with the wrong turns |
| [The versions](docs/VERSIONS.md) | what changed from 1.03 to 1.19f and in the Japanese version, read from the code |
| [Lessons](docs/LESSONS.md) | what another decompilation project can use: method, checks, working with AI, cost |
| [The compiler](docs/COMPILER.md) | how Visual C++ 5 turns C++ into machine code, sorted by what you see when it doesn't match |
| [The tools](docs/TOOLING.md) | the way from the program to a checked match, and what each script does |
| [Game mechanics](docs/mechanics/README.md) | twelve pages: combat, the Avatar's growth, spells, rituals, items, prices, quests (spoilers), creature AI, loot, daily life, movement, the world |
| [The source tree](docs/SOURCE_TREE.md) | how the [source](https://github.com/KarlClinckspoor/u9_decomp) is organised, by subsystem, with the number of files and functions |
| [The engine](docs/ENGINE.md) | how the program is built: its parts and the technology behind them |
| [Unused code](docs/UNUSED.md) | what lies in the program but is never used |
| [Code review](docs/CODE_REVIEW.md) | bugs and fragile spots of the original program, sorted by how serious they are, and which of them we have corrected |
| [Linux port](docs/LINUX_PORT.md) | how the game runs on Linux without Wine, the corrections and the menu, how it was compared with the original, and what ties the game to Windows. The port itself is in [u9_decomp](https://github.com/KarlClinckspoor/u9_decomp), folder `port/` |
| [Research notes](docs/EXE-RESEARCH.md) | combat tables, dialogue files, fonts, trigger scripts |
| [data/source_tree.txt](data/source_tree.txt) | the names of all source files, as a tree |
| [data/functions.tsv](data/functions.tsv) | every function: address, size, our name, class, kind, how sure we are of the name (H high, M medium, L low), and one line on what it does. "Used by the game" means only that some address in the program refers to the function; a few of these have no caller |

## How it was done

Most of the work was done by AI: Claude models wrote the source, function by function, and scripts checked every result against the original bytes. A person chose the goals and decided the doubtful cases. The first function matched on 5 December 2026.

![AI tokens per matched function, by kind of work](docs/img/cost.svg)

The last few functions cost far more than all others. Their figure is an upper limit, because the same tokens also paid for clean-up work. The tokens of the session that directed the workers were not recorded and are not included. The numbers behind the images are in [data/](data).

## Using the tools

The scripts are published as they were used. They expect the full project around them, so they are meant for reading and borrowing, not for running as they are. You would need your own copy of the game, your own copy of the compiler, Wine and Python.

## Legal

This is a fan research project. It isn't affiliated with or endorsed by the owners of *Ultima*. This repository contains no game files, no decompiled source and no part of the compiler. The texts and scripts are under the [MIT licence](LICENSE). It covers our own work, not the game.
