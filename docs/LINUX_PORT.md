# The Linux port

**It runs, without Wine.** This page tells where the port stands, how it was compared with the original, and what ties the game to Windows.

## State of the port, 1 January 2027

A small Linux program loads the player's own copy of the game and stands in for Windows. A new OpenGL renderer stands in for Glide. No Wine is needed. It runs two programs:

* **the original `u9.exe`**, unchanged;
* **the clang build**, `u9_clang.exe`: `u9.exe` with 9,566 of its 10,034 functions compiled anew by clang from our source. The rest is original: very short functions, assembly, and what GOG changed. The same file is meant for Windows too, with our `glide2x.dll`. The Windows version is a **beta**: it was tried in Wine, and briefly on real Windows.

**Download:** the [releases of u9_decomp](https://github.com/KarlClinckspoor/u9_decomp/releases) have a package for Linux and one for Windows. Each contains a patch, not the game: it makes the clang build out of your own `u9.exe`, either the one GOG sells or the unofficial 1.19f. The official versions up to 1.18 are encrypted by their copy protection and can't be patched; owners of the CD install 1.19f first. The source is in the [same repository](https://github.com/KarlClinckspoor/u9_decomp), folder `port/`.

| Part | State |
|---|---|
| Loader: files, threads, time, settings, window, mouse, keyboard | works |
| Renderer | works. The same scene drawn by nGlide and by the new renderer differed by 1.8 of 255 on average, moving clouds included |
| Movies | work, with the free decoder pl_mpeg (MIT license) |
| Sound | mixed and handed to SDL; sounds right in play on Linux. Without Doppler effect and EAX reverb |
| Saving and loading | works, both ways between Windows and Linux; tested by calling the functions, not by clicking through the journal |
| Mods | changed tables, texts and conversations work from text files, also with the original program. Two examples with code of their own are in the packages: a football pitch and a flintlock with a shooting range |
| Corrected faults | 34, with 33 switches; clang build only ([list](CODE_REVIEW.md#corrected-by-switches)) |
| Menu in the running game | works; clang build only (below) |
| Dialog windows of Windows, file windows | missing. The game needs them only for debugging and for error messages |
| Clean-up after a fault through the Windows mechanism | missing; we never saw the game use it |
| 64 bits, other processors | not planned |

Needed on the computer: 32-bit SDL2 and 32-bit OpenGL drivers. The renderer setting in `Options.ini` does not matter on Linux; the loader always answers with Glide.

**Not tested yet:** many hours of play by a person. The Windows version was tested in Wine, and briefly on real Windows 11 (2027-01-02). Shorter sessions on a computer with a graphics card and sound went well.

### The menu

Ctrl+F11 opens a window over the game, drawn with Dear ImGui. The game stands still while it is open.

| Page | What |
|---|---|
| Crash fixes, Bug fixes, Balance | the switches for corrected faults, on three pages |
| Keys | a new key for every command. The original file of keys stays as it is |
| Cheats | the developers' commands that are still in the program |
| Settings | 26 options of `Options.ini`; those that can change at once do |
| Spicy | 61 of the developers' test functions that are complete in the program but had no name in its list of commands ([Unused code](UNUSED.md#test-keys-that-are-not-connected)) |

### How it was compared with the original

The loader can run the game with a clock of its own, without picture and sound. Then every run is the same, and two programs can be compared event by event. Some differences are only chance: the last digits of a calculation differ, and from there on a fight goes another way. To measure that, the original was also run with another rounding. Only what lies outside all runs of the original counts as a fault.

| Test | Result |
|---|---|
| 44 places on 25 maps, two minutes each | no crash; 21 the same in everything compared, 23 inside the spread of the original |
| A whole day: hours and light | the same |
| Saved games of these places, value by value | only rounding, addresses and values that the game never sets |
| The switches for corrected faults, on, off and in the original | 126 of 126 checks |
| 38 spells and the binding ritual | 42 of 42 checks |
| Menu | 122 of 122 checks |
| The story from Earth to the good ending, in 88 stages | both programs reach the end, with the same story flags and items |

The story was played by a script. It jumps between the places, does not fight, and starts many levers and puzzles directly. So it shows that story, items, saves and scenes fit together to the end, not that every way can be walked. The same stages were then run with window, movies and sound mixing: 78 of 87 agreed at the first try. The others came from the script (answers given blindly, creatures killed by a call) or from UR-163, a crash that the original has too.

These comparisons found about 80 places where our source gave an argument of the outer of two nested calls to the inner one. Visual C++ 5 makes the same bytes from the wrong text, so the matching could not see it; with clang the sea was silent and explosions were wrong. **A byte match does not prove that the text is right.** They also found three crashes of the original on the way of the story (UR-161 to UR-163).

## What ties the program to Windows

Of 10,132 functions (counted in the source of 1.19f), **502 call Windows directly**. 192 of these only ask for the time. Outside the window library OFC, the game uses 155 different Windows functions: files, memory and three threads (`KERNEL32`), settings, window and input (`USER32`), a few fonts (`GDI32`), DirectSound, DirectShow for the movies, and Direct3D 6, Direct3D 7 or Glide for the picture.

The renderer was easier than usual. The program computes movement, light and projection itself and hands finished triangles to a class called `Rasterizer`. The port keeps the Glide renderer of the game and replaces the Glide library below it.

## What ties the source to the old compiler

1. **32 bits.** Addresses are stored in 4-byte fields throughout, offsets into objects are written as numbers, and file records are used in memory as they are. That is why 64 bits is another, much larger project. Linux still runs 32-bit programs, with the 32-bit libraries installed.
2. **Many views of the same class.** The matching needed each source file to declare only what it uses, so one class can appear under several names. 17,314 names stand for 4,497 real addresses. An ordinary linker cannot join that; our own (`port/link.py`) can.
3. **Object layout.** Tables of virtual functions and the way functions are called follow Microsoft's rules. clang can produce such code on Linux, and our linker can place it. gcc cannot.
4. **Exceptions.** No `throw` was found in the source, and only one file has a `try` block. The clean-up code that the compiler added everywhere uses a Windows mechanism (`fs:0`); with exceptions switched off it disappears.

**Small differences in calculation remain.** The old compiler keeps numbers in 80-bit registers. We compile for the same registers, but the last bits differ, and code that compares for equality may behave differently.

U9GL, the OpenGL renderer for Windows by another project, showed only a black screen in a test of a few minutes in Wine, set up by hand; Wine is not a system it supports.
