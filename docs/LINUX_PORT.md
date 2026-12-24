# Is a Linux port possible?

Evaluated on 2026-12-24, on the matched source of version 1.19f and with tests on this computer.

> **Update, same day: it runs.** The way recommended below was tried, in a simple form. A small Linux program (`port/linux`, 83 KB of C) loads the player's own `u9.exe` and stands in for Windows; a new OpenGL renderer (`port/glide`) stands in for Glide. The game plays without Wine: opening, open world, journal, armor, fights, spells, conversations, movies, saving and loading. Saved games can be exchanged with the Windows version. The same loader runs the hybrid program, with 9,561 of 10,029 functions compiled by clang.
>
> So far all tests ran on an invisible screen, with a software OpenGL driver and without audible sound. **Not tested yet:** a real graphics card, real sound, hours of play. See [State](#state-of-the-port). The sections before it are the evaluation made beforehand; where the port went another way, a note says so.

**Yes, as a 32-bit program that uses the player's own copy of the game.** Nothing found rules it out. A 64-bit port is a different, much larger project. Playing on Linux through Wine already works today.

## What was tried

| Test | Result |
|---|---|
| Original program (GOG) in Wine 10, own prefix, 1024x768 | starts, plays the opening, reaches the bedroom |
| Hybrid program: 9,559 functions compiled by clang 21 on Linux, the rest original | the same; the Avatar walks and the camera turns with the keys and the mouse |
| Text on the screen | black instead of colored in **both** programs. It comes from Direct3D in Wine; with Glide (nGlide or the new renderer) the colors are right |
| Movies in Wine | black picture with the original program, so they were switched off for the tests. Cause not studied |

U9GL, the OpenGL renderer for Windows, was tried for a few minutes in the same Wine setup (version 0.6.6, original game, set up by hand without its launcher, software OpenGL driver). Its files load and the game keeps running beside them with Direct3D. With its own renderer switched on (`rasterizer5`, `own_renderer_life`, renderer 3 in `Options.ini`) the screen stayed black for 45 seconds, without a crash. The cause was not studied; the setup by hand or the software driver may be to blame. U9GL supports only Windows officially.

Later the same day saving, loading, fights and the open world were tried as well; they work. Not tried: audible sound, a real graphics card.

The hybrid matters for a port because it shows that the source compiled by a modern compiler behaves well enough to start and play, not only that it compiles.

## What ties the program to Windows

Of 10,132 functions, **502 call Windows directly**. 192 of these only ask for the time. Outside the window library OFC, the game uses 155 different Windows functions.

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
6. **Inline assembly.** 61 blocks. clang accepts them. The hand-written drawing routines belong to the software renderer and could be left out.
7. **Run-time library.** `printf`, `fopen` and the like are Microsoft's, inside the program. They would be connected to the ones of Linux.

## Ways to do it

| | Way | Result | Judgment |
|---|---|---|---|
| 1 | Wine with the hybrid program | Playable today, bugs can be fixed in source | Already there. Best base for fixing the game |
| 2 | Native 32-bit program: our linker, clang, data from `u9.exe`, a thin layer in place of Windows, OpenGL renderer | A real Linux program without Wine | **Recommended.** Each step can be tested against the original |
| 3 | Clean source first (one header per class, data as source), then an ordinary build | Like a normal open project, later perhaps 64 bits | The proper end state, but thousands of files to unify before the first picture |

Way 2 does not waste anything for way 3.

## Proposed order for way 2

This was the plan. The port did not wait for the end of steps 1 and 2: the loader starts the original program as well as the hybrid. Step 4 is still to do.

1. Finish the hybrid: compare all functions in the emulator, play a longer test, and remove the differences found.
2. Write the new parts **inside the hybrid, still in Wine**, one at a time: first the OpenGL renderer, then sound, movies, input. The original parts stay available for comparison.
3. When nothing calls Direct3D, DirectSound or DirectShow any more, replace the remaining Windows calls and the run-time library, and start the image with a small Linux loader.
4. Test on several computers, then packaging.

Step 2 already helps Windows players: a modern renderer without wrappers.

## Risks

- **Small differences in calculation.** The old compiler keeps numbers in 80-bit registers. We compile for the same registers, but the last bits differ, and code that compares for equality may behave differently.
- **Speed bugs.** Parts of the game count frames. Without a limit they misbehave on a fast computer, as in the original.
- **Hidden errors of the original** that did no harm by luck, such as unset variables. The emulator found some already.
- **Rights.** The source is a reconstruction of a commercial program. A port could be shared as tools and patches that need the player's own copy; the source and the hybrid program must stay private. This is not legal advice.

## State of the port

| Part | State |
|---|---|
| Loader: files, threads, time, settings, window, mouse, keyboard | works |
| Renderer | works. The same scene drawn by nGlide and by the new renderer differs by 1.8 of 255 on average, moving clouds included |
| Movies | work, with the free decoder pl_mpeg (MIT license): start, skip, end, and return to the game |
| Sound | mixed and handed to SDL; only tested with a silent output. Without Doppler effect and EAX reverb |
| Saving and loading | works, both ways between Windows and Linux; tested by calling the functions, not by clicking through the journal |
| Changed tables, texts and conversations | work (`port/mods`) |
| Dialog windows of Windows, file windows | missing. The game needs them only for debugging and for error messages |
| Clean-up after a fault through the Windows mechanism | missing; no use of it was seen |
| 64 bits, other processors | not planned |

Needed on the computer: 32-bit SDL2 and 32-bit OpenGL drivers. The renderer setting in `Options.ini` does not matter; the loader always answers with Glide.
