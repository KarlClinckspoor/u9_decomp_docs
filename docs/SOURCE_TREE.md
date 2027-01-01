# The source tree

The reconstructed source of `u9.exe` is in a repository of its own, [u9_decomp](https://github.com/KarlClinckspoor/u9_decomp). This page shows how it is organised. It is made by [tree.py](../tools/public/tree.py) from the real folders.

A file is named after its class and, if it holds one function, after that function. A number in a name is the address in the program. The names are ours; the original file names are not known.

```
u9exe/
├── src/        the program, by subsystem (table below)
├── include/    class declarations, in the same folders
├── stubs/      placeholders that the linker needs, not part of the program
├── asm/        tables between the functions, and unused code as bytes (the hand-written assembly is in src/render/software)
├── config/     lists: symbols with address and size, functions, names
├── tools/      build, comparison, emulator checks (most are in this repository too)
├── tests/      recorded inputs for the behavior check
├── versions/   makes the other versions of the program from 1.19f
├── port/       the clang build and the Linux port (in u9_decomp)
├── docs/       notes
├── reference/  reports and the first decompiler export
├── Makefile    make build, make check
└── build/      results, not stored
```

## `src/` by subsystem

| Folder | Content | Files | Functions | KB of code |
|---|---|--:|--:|--:|
| `activity/` | daily life of the NPCs: walking to work, sleeping, sitting | 61 | 1,074 | 89 |
| `actor/` | people: NPC records, the Avatar, appearance, inventory | 62 | 354 | 102 |
| `ai/` | behavior of creatures and people | 183 | 1,081 | 206 |
| `animation/` | animation files and playback | 17 | 76 | 13 |
| `combat/` | attacks, damage, weapons, armor, projectiles | 39 | 168 | 39 |
| `conversation/` | talks: one class for each person, plus the reply menu | 312 | 1,371 | 692 |
| `debug/` | debug drawing, profiler | 11 | 67 | 11 |
| `effects/` | particles and weapon trails | 32 | 161 | 97 |
| `game/` | start, main loop, clock, global objects | 22 | 180 | 47 |
| `input/` | key commands, mouse | 27 | 179 | 35 |
| `io/` | files, archives (FLX), settings | 31 | 191 | 18 |
| `light/` | lights, weather, sky | 29 | 167 | 65 |
| `magic/` | spells and rituals | 113 | 619 | 129 |
| `math/` | vectors, matrices, rotations, random numbers | 41 | 126 | 19 |
| `mesh/` | 3D models | 37 | 118 | 21 |
| `movement/` | movement of people, creatures, ships; path finding | 135 | 662 | 175 |
| `movie/` | movie window | 5 | 10 | 3 |
| `ofc/` | window library of the developers | 21 | 100 | 18 |
| `physics/` | collision | 42 | 165 | 66 |
| `process/` | scheduler: everything that lasts is a process | 11 | 65 | 4 |
| `render/` | camera, pictures, common part of the renderers | 59 | 287 | 78 |
| `render/directx6/` | Direct3D 6 renderer | 43 | 243 | 70 |
| `render/directx7/` | Direct3D 7 renderer | 19 | 79 | 39 |
| `render/glide/` | Glide renderer (3dfx) | 17 | 88 | 18 |
| `render/software/` | software renderer | 21 | 54 | 21 |
| `sound/` | sound effects, speech, music | 60 | 348 | 57 |
| `ui/` | windows, books, text, buttons | 207 | 820 | 164 |
| `usecode/` | items that do something: doors, levers, keys | 70 | 400 | 116 |
| `util/` | lists and other small helpers | 9 | 26 | 2 |
| `world/` | maps, objects, ground, rooms, triggers | 123 | 651 | 207 |
| **all** | | **1,859** | **9,930** | **2,621** |

The functions are counted by their description lines; about 200 functions without one are missing here. There are also 1,625 class headers in `include/`, 1,451 placeholder files in `stubs/`, and 1 assembly files.

Why so many files, and several headers for one class? The old compiler lets the number and order of declarations influence its choice of registers. Files were matched one by one, each with the declarations that give the right bytes. Files of a class were joined afterwards wherever that changed no byte.

Every file is listed in [data/source_tree.txt](../data/source_tree.txt).
