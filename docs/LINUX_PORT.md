# The Linux port

**Is a Linux port possible? Yes, and it runs.** The first section tells where it stands. The rest is the evaluation made on 2026-12-24, before the work began, on the matched source of version 1.19f.

## State of the port, 27 December 2026

A small Linux program loads the player's own copy of the game and stands in for Windows. A new OpenGL renderer stands in for Glide. No Wine is needed. It runs two programs:

* **the original `u9.exe`**, unchanged;
* **the clang build**, `u9_clang.exe`: `u9.exe` with 9,566 of its 10,034 functions compiled anew by clang from our source. The rest is original: very short functions, assembly, and what GOG changed. The same file is meant for Windows too, with our `glide2x.dll`; that was tried in Wine only.

Neither program can be downloaded here: the clang build contains the game, and the source of the port is not public.

| Part | State |
|---|---|
| Loader: files, threads, time, settings, window, mouse, keyboard | works |
| Renderer | works. The same scene drawn by nGlide and by the new renderer differed by 1.8 of 255 on average, moving clouds included |
| Movies | work, with the free decoder pl_mpeg (MIT license) |
| Sound | mixed and handed to SDL; sounds right in play on Linux. Without Doppler effect and EAX reverb |
| Saving and loading | works, both ways between Windows and Linux; tested by calling the functions, not by clicking through the journal |
| Changed tables, texts and conversations | work, from text files, also with the original program |
| Corrected faults | 34, with 33 switches; clang build only ([list](CODE_REVIEW.md#corrected-by-switches)) |
| Menu in the running game | works; clang build only (below) |
| Dialog windows of Windows, file windows | missing. The game needs them only for debugging and for error messages |
| Clean-up after a fault through the Windows mechanism | missing; we never saw the game use it |
| 64 bits, other processors | not planned |

Needed on the computer: 32-bit SDL2 and 32-bit OpenGL drivers. The renderer setting in `Options.ini` does not matter on Linux; the loader always answers with Glide.

**Not tested yet:** real Windows (the Windows version was only tried in Wine), many hours of play by a person. Shorter sessions on a computer with a graphics card and sound went well.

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
| 17 fixes (state of 2026-12-27), on, off and in the original | 70 of 70 checks |
| 38 spells and the binding ritual | 42 of 42 checks |
| Menu | 109 of 109 checks |
| The story from Earth to the good ending, in 88 stages | both programs reach the end, with the same story flags and items |

The story was played by a script. It jumps between the places, does not fight, and starts many levers and puzzles directly. So it shows that story, items, saves and scenes fit together to the end, not that every way can be walked. The same stages were then run with window, movies and sound mixing: 78 of 87 agreed at the first try. The others came from the script (answers given blindly, creatures killed by a call) or from UR-163, a crash that the original has too.

These comparisons found about 80 places where our source gave an argument of the outer of two nested calls to the inner one. Visual C++ 5 makes the same bytes from the wrong text, so the matching could not see it; with clang the sea was silent and explosions were wrong. **A byte match does not prove that the text is right.** They also found three crashes of the original on the way of the story (UR-161 to UR-163).

## The evaluation of 2026-12-24

**Yes, as a 32-bit program that uses the player's own copy of the game.** Nothing found rules it out. A 64-bit port is a different, much larger project. Playing on Linux through Wine already worked before the port.

## What was tried

| Test | Result |
|---|---|
| Original program (GOG) in Wine 10, own prefix, 1024x768 | starts, plays the opening, reaches the bedroom |
| Clang build: 9,559 functions compiled by clang 21 on Linux, the rest original | the same; the Avatar walks and the camera turns with the keys and the mouse |
| Text on the screen | black instead of colored in **both** programs. It comes from Direct3D in Wine; with Glide (nGlide or the new renderer) the colors are right |
| Movies in Wine | black picture with the original program, so they were switched off for the tests. Cause not studied |

U9GL, the OpenGL renderer for Windows, was tried for a few minutes in the same Wine setup (version 0.6.6, original game, set up by hand without its launcher, software OpenGL driver). Its files load and the game keeps running beside them with Direct3D. With its own renderer switched on (`rasterizer5`, `own_renderer_life`, renderer 3 in `Options.ini`) the screen stayed black for 45 seconds, without a crash. The cause was not studied; the setup by hand or the software driver may be to blame. U9GL supports only Windows officially.

Later the same day saving, loading, fights and the open world were tried as well; they work. Not tried: audible sound, a real graphics card.

The clang build matters for a port because it shows that the source compiled by a modern compiler behaves well enough to start and play, not only that it compiles.

## What ties the program to Windows

Of 10,132 functions (counted in the source of 1.19f), **502 call Windows directly**. 192 of these only ask for the time. Outside the window library OFC, the game uses 155 different Windows functions.

The column "Replacement" is the plan. In the port, sound is mixed by a mixer of our own over SDL2 instead of OpenAL, and the new renderer stands behind Glide.

| Part | Used for | Replacement | Size of the job |
|---|---|---|---|
| Time (`GetTickCount`, `timeGetTime`) | everywhere | one function | trivial |
| Files, memory, threads, events, critical sections (`KERNEL32`) | loading in the background, three threads | POSIX, or SDL | small; file names need a search that ignores upper and lower case |
| `options.ini` (`GetPrivateProfile...`) | settings | small INI reader | small |
| Registry (`ADVAPI32`) | path of the installation | a setting | trivial |
| Window, mouse, keyboard (`USER32`) | main window, input | SDL | medium |
| Window library OFC (`USER32`, `GDI32`) | main window, dialogs, debug windows | keep the few parts the game needs | medium; which parts is the first thing to find out |
| Text (`GDI32` fonts) | some fonts are drawn by Windows | SDL_ttf or the bitmap fonts of the game | small to medium |
| DirectSound with 3D and EAX | sound effects, speech, music | OpenAL | medium |
| Quartz (DirectShow) | movies; the files are plain MPEG-1 with MP2 sound | a small MPEG-1 decoder | small |
| Direct3D 6, Direct3D 7, Glide | pictures | one new renderer in OpenGL | the largest single part |

### The renderer

This is easier than usual. The program computes movement, light and projection itself, and hands finished triangles on the screen to a class called `Rasterizer`. Four renderers already share this interface: Direct3D 6, Direct3D 7, Glide and software. About 17 of its functions are empty or trivial in the base class and are filled in by each renderer: textures, materials, triangles, lines, begin and end of a frame, screenshot. A fifth renderer for OpenGL would sit beside them, and the rest of the game would not notice. (The port took a shorter way: it keeps the Glide renderer of the game and replaces the Glide library below it.)

## What ties the source to the old compiler

1. **32 bits.** Addresses are stored in 4-byte fields throughout, offsets into objects are written as numbers, and file records are used in memory as they are. That is why 64 bits is another project. As a 32-bit program none of this matters. Linux still runs 32-bit programs, with the 32-bit libraries installed.
2. **Many views of the same class.** The matching needed each source file to declare only what it uses, so one class can appear under several names. 17,314 names stand for 4,497 real addresses. An ordinary linker cannot join that. Our own linker (`port/link.py`) already can. In the long run the views should be merged into one header per class. For a port the bytes no longer have to match, so this becomes possible, step by step.
3. **Data.** The source has the code, but nearly all tables and texts (about 1 MB) still come from `u9.exe`. The port must read them from the player's program at the start, or they must be written out as source, which could then not be published.
4. **Object layout.** Tables of virtual functions and the way functions are called follow Microsoft's rules. clang can produce such code on Linux, and our linker can place it. gcc cannot, so clang is the compiler for a port.
5. **Exceptions.** No `throw` was found in the source, and only one file has a `try` block. The clean-up code that the compiler added everywhere uses a Windows mechanism (`fs:0`); with exceptions switched off it disappears.
6. **Inline assembly.** About 150 blocks in about 100 files. clang accepts them. The hand-written drawing routines belong to the software renderer and could be left out.
7. **Run-time library.** `printf`, `fopen` and the like are Microsoft's, inside the program. They would be connected to the ones of Linux.

## Ways to do it

| | Way | Result | Judgment |
|---|---|---|---|
| 1 | Wine with the clang build | Playable today, bugs can be fixed in source | Already there. Best base for fixing the game |
| 2 | Native 32-bit program: our linker, clang, data from `u9.exe`, a thin layer in place of Windows, OpenGL renderer | A real Linux program without Wine | **Recommended.** Each step can be tested against the original |
| 3 | Clean source first (one header per class, data as source), then an ordinary build | Like a normal open project, later perhaps 64 bits | The proper end state, but thousands of files to unify before the first picture |

Way 2 does not waste anything for way 3.

## Proposed order for way 2

This was the plan. The port did not wait for the end of steps 1 and 2: the loader starts the original program as well as the clang build. Steps 1 to 3 are done as far as the port needs them; step 4 is still to do.

1. Finish the clang build: compare all functions in the emulator, play a longer test, and remove the differences found.
2. Write the new parts **inside the clang build, still in Wine**, one at a time: first the OpenGL renderer, then sound, movies, input. The original parts stay available for comparison.
3. When nothing calls Direct3D, DirectSound or DirectShow any more, replace the remaining Windows calls and the run-time library, and start the image with a small Linux loader.
4. Test on several computers, then packaging.

Step 2 already helps Windows players: a modern renderer without wrappers.

## Risks

- **Small differences in calculation.** The old compiler keeps numbers in 80-bit registers. We compile for the same registers, but the last bits differ, and code that compares for equality may behave differently.
- **Speed bugs.** Parts of the game count frames. Without a limit they misbehave on a fast computer, as in the original.
- **Hidden errors of the original** that did no harm by luck, such as unset variables. The emulator found some already.
- **Rights.** The source is a reconstruction of a commercial program. A port could be shared as tools and patches that need the player's own copy; the source and the clang build must stay private. This is not legal advice.
