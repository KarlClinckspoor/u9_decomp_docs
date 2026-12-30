# The story: from one function to every version

This is how the main program of *Ultima IX: Ascension* was turned back into C++ source code, between 5 and 28 December 2026. Most of the work was done by AI models, directed by one maintainer. The story includes the detours and the wrong claims, because they explain the result better than the final number does.

## What "matched" means

The game was compiled in the late 1990s with Microsoft Visual C++ 5.0. A compiler turns source code into machine code, and most of what the programmer wrote is lost: names, comments, the shape of the code.

A **matching decompilation** tries to write source code that the same old compiler turns into the same machine code. If our version of a function and the original have the same instructions, the same registers and the same order, the function is **matched**.

Two limits belong to that word here:

- Addresses are compared through a list of names. When the original calls a function at some address, our code must call the function that the list puts at that address. We do not produce a complete, identical .exe.
- The same machine code can come from different source texts. A match proves that the machine code is the same. It does not prove that the original programmer wrote it that way, and not even that our text means the same: in about 80 places an argument stood in the wrong call, and the old compiler made the same bytes from it (see [Does it run?](#does-it-run)).

A function that is almost right is called a **near miss**. Near misses take up much of this story.

![Matched functions over time, and the share of the game code matched from C++](img/progress.svg)

The lower graph counts only C++ code. It ends at 89.9 %, because the rest of the goal is assembly and tables.

The curve does not always go up, and some steps are not new matches. The goal itself was measured wrongly several times. The section on wrong counts explains each jump.

## The first match, and a first plan

The repository began in November 2026 as a level editor for the game. To understand the game's rules, its program had been taken apart with Ghidra, a free tool that translates machine code into rough C. That output is good for reading, but it cannot be compiled back into the game.

On 5 December a plan was written. It said that matching the program would be comparable to projects that took teams several years, and that a full match was only a stretch goal. The first question was whether we had the right compiler at all.

That was answered the same morning. A combat function of 105 bytes came out identical, using Visual C++ 5.0 with Service Pack 3. By the next day 167 of 178 checked objects matched.

This looked better than it was. The first sessions were run with a DeepSeek model through the Qwen Code tool. They picked very small functions, many of them one instruction long. On 6 December Claude Opus 5.5 reviewed the work and measured it in bytes instead of functions: about 0.18 % of the code. No function over 256 bytes had been matched, and those functions made up 79 % of the program.

The review also found claims that did not hold:

- "The easy functions are used up." What had run out was the search filter, which skipped every function that calls another one.
- "These near misses are proven immovable." Only changes inside the function had been tried. Declaring global variables by name, instead of by address, solved five of them the same day.
- "The placement tool is complete." Its output differed from the game in 541 bytes.

The review kept the good parts: the compiler was identified correctly, the checking method was sound, and failures had been written down. It made its own mistake too. It praised the finding that the game was *not* built with a certain inlining option. Seventeen days later that finding turned out to be wrong.

## Workers

The project gained no real traction with that first setup. It took off when tests with the Claude models Sonnet and Opus began.

One AI session cannot hold thousands of functions in mind. So the work was split: one lead session keeps the tools, the rules and the final check, and **workers** each get a small package, a set of tools and a limit on attempts.

Which model should do it? On 7 December nine functions were given to Claude Sonnet and Claude Opus under equal conditions. Both solved the same eight. Opus needed 9 attempts for them and Sonnet 18, but the token use was nearly the same. Sonnet was the cheaper model per token, so Sonnet became the worker.

That test had a side result. Three of the nine functions were ones that the earlier sessions had filed as impossible. Both models solved all three. In each case our idea of the source had been wrong, not the compiler: a wrong type, a function that returns something, and a small helper the authors had written in assembly.

Two days later other models were tried on fresh functions. Sonnet solved 6 of 9. Kimi K3.1 Pro solved 2 of 3, at about the same estimated cost per solved function but more slowly. DeepSeek V4.1 Flash solved 1 of 3. Two Qwen models and GLM 5.4 solved none, with between one and four tries each. The samples are small, so this is not a ranking. It was enough to stay with Sonnet.

## Families and generators

A large program repeats itself. Hundreds of functions differ only in a few addresses or numbers. On the night of 7 to 8 December, two rounds of nine workers solved sample members of such families, and a script wrote the rest. The count went from 273 to 2,087 matches in about nine hours.

Bytes were another matter: 2,087 functions were still only 6.5 % of the code. The next large step came from the characters. Every person you can talk to in the game has a conversation function, some of them very long. They follow a fixed pattern, so a script was written that reads the original machine code and writes the C++ for it.

On the evening of 12 December its first run matched 136 conversations at once. Byte coverage went from 13.8 % to 22.4 % in one step, and to 30.2 % by the next morning. Similar generators followed for tables and for saving and loading.

At the same time the hand-written assembly got its own line in the count. The game has a **software rasterizer**, code that draws 3D graphics without a graphics card, written directly in machine instructions. There is no C++ to recover, so an assembly source that gives the same bytes counts as done.

## Reading the compiler instead of guessing

The usual way to fix a near miss is to write the same thing differently and compile again. It often works. When it fails, it can fail for thousands of variants.

On 13 December we began to watch the compiler itself. A small debugger runs the compiler's second half and logs its decisions: which variable gets a register first, and why. The first function solved this way fell the same morning, and eight more near misses followed.

Over the next ten days the same method explained how the compiler orders the two operands of an addition, how it reorders instructions, how it lays out the stack, and when it joins two equal endings. One result still sounds like a joke. **Unused declarations in front of a function can change its code.** They make no code themselves, but they shift the compiler's internal numbering, and that numbering breaks ties.

This is useful and also uncomfortable. Some matches need a block of meaningless declarations at the top of the file, in a few cases tens of thousands. The original surely had large header files there instead. We count these as matches, and we say that the padding is a stand-in.

Packages of unsolved functions also went out as puzzles to a separate AI session, with everything needed to test an answer. It sent back solutions and new rules. One package was given to both Claude and ChatGPT, but ChatGPT could not run the compiler there, so only Claude's answers were judged.

By 16 December, after 23 batches grouped by neighbourhood in memory, there were 6,289 matches.

## The numbers were wrong, more than once

Every checker had holes, and we found them one at a time.

**Missing code.** The function list came from Ghidra. An audit on 16 December found 925 stretches of code, 182 KB, that no entry covered. Nearly all of it was code that nothing in the game calls. The goal grew, so the matched share fell from 47.0 % to 43.7 % in one evening without a single match being lost.

**Counting too generously.** Those 182 KB were first filed as assembly and therefore as done. On 23 December this helped the total to 99.26 %. An independent review of all assembly, finished the same day, said that almost all of it was ordinary compiled C++. It was put back as open work, and within the hour the total read 94.4 %.

**Truncated matches.** Some functions in the list ended too early. Three "matches" had only been compared up to the wrong end. One had been checked for 15 of its 343 bytes. They were taken out and solved again later.

**Swapped names.** The entries for two library functions, `acos` and `asin`, were exchanged. Eight finished functions called the wrong one and passed. The checker trusts the list of names, so an error in the list is invisible to it.

**A letter.** One function used the text `"%i"` where we had written `"%d"`. Both print a whole number. The build trusted our list for the contents of this text, so the error stayed hidden until a new tool compared them.

**Tables.** The compiler puts jump tables, lists of addresses for `switch` statements, between the functions. Some were counted as part of a function, some as tables, and many not at all. One "table" of 40 bytes was really the end of a function and was counted twice. In the end all tables went in on their own line, which made the goal about 25 KB larger.

Each hole was closed in the tools, and the important ones got a test that has to fail. Without such a test a checker only shows that it can say yes.

## Night shifts, then a larger model

Since 9 December there had been a second kind of check, and on 21 December a better version was ready. It runs the original and our version in an emulator with the same inputs and compares what they do. It proves nothing about a match, but it finds mistakes in the logic. A near miss with wrong logic can look closer than one with right logic.

On the night of 21 to 22 December, four rounds of twelve Sonnet 5.6 workers added 391 matches. By then half of the code was matched from C++. The easy functions were nearly gone.

From then on most of the work went to Claude Opus 5.6. By the afternoon of 23 December its rounds had matched another 1,221 functions. Among them was the interpreter for visual effects, 12 KB, which needed a study of how the compiler schedules instructions. Then came the giants: the conversation of Raven (30 KB), the function that builds effects (36 KB), and one single function of 91 KB, which Ghidra had split into four.

One idea closed about twenty old near misses in a single sweep. The functions had been declared with the wrong **calling convention**, the agreement on how arguments are passed. The arguments looked the same either way, but the compiler orders the instructions after a call differently.

## The target was not clean

Some functions contained code that no compiler would write: a jump into an unused corner of the file, or a row of empty instructions where a call had been.

The explanation was that somebody had edited the finished program. The version sold by GOG is an unofficial patch, 1.19f, with about ten later edits made directly in the .exe. A comparison with a clean 1.19f showed all of them. They include a changed display mode call, different handling of losing the window focus, and a changed mouse constant. We had also suspected one more function of being edited by hand. That was wrong: it later matched like any other.

On 23 December the project switched its target to 1.19f. The edited functions could now be matched like any other. The GOG edits are kept as a separate list.

## Code nobody runs

The unused code was then decompiled as well: 1,423 functions in the final count. This was quick, because most of them are small and by now the rules were known. Four rounds matched 1,415 functions for about 5,500 tokens each.

It is also some of the most interesting code: debugging keys, drawing functions that were cut, an older version of the moongate travel, parts of Microsoft's own DirectX samples.

After that came a clean-up. Some matches relied on tricks, such as a condition that is never true. Fresh workers were asked what a person would have written, and natural forms were found for most of them. This also corrected the old claim about the inlining option. Large parts of the game *were* built with it (`/Ob2`); the user interface library was not, and the conversations probably not. More than 2,500 workaround lines could be deleted, and the compiled code stayed the same.

## The last four

On the evening of 23 December four functions were open. We had tried thousands of variants. Each one ended differently.

**The plain rewrite (4E1830).** This function builds a coordinate frame from a triangle. We were 22 instructions away, using ever stranger float expressions. An outside solver sent the answer: the simplest possible text, with a few variables reused and some differences written out again. We had been too clever.

**The idea, the trace and two tricks (54F850).** This is the interpreter for the game's trigger scripts, 1,470 instructions long. The same outside solver had an idea for the part that was wrong. A worker with the tracing tools finished it. Two places still use forms that no one would write naturally, such as a choice between two identical branches. The maintainer accepted both, and they are marked in the source.

**The struct (5A2450).** An unused function that draws a line. Four instructions were in the wrong order, and about 20,000 variants had not moved them. The outside solver narrowed it down to one decision of the compiler's scheduler. A worker traced that decision, and in about 25 minutes, by the notes, it had the cause: the colour is not a plain number but a small struct passed by value. With that, all four fell into place, without a trick.

**The open one (4F3CE0).** This one stores a character's position. Three of its 114 instructions differ. We know why: the compiler joins two values that it kept apart in the original. We do not know what source text keeps them apart. In the emulator test it behaves the same as the original. On 23 December it stayed open: the missing 369 bytes. It was solved three days later (see below).

## A blind test

Before the last two solutions were in, we asked how much of this came from the project's knowledge. Opus 5.6 and Claude Fable each got three of these functions as raw disassembly, with the compiler and a checker. They got no source, no notes and no rules.

| Function | Instructions | Opus 5.6: still different | Fable: still different | Project before the last push |
|---|---:|---:|---:|---:|
| 5A2450 | 140 | 6 | 6 | 4 |
| 4F3CE0 | 114 | 7 | 11 | 3 |
| 54F850 | 1,470 | 99 | 113 | 9 |

Neither solved one. Both came close within about 80 minutes, for 117,000 and 209,000 tokens. On the two small functions they got stuck in the same places as we had. That suggests the rest of our source for them is probably right.

## After 19 days

At the end of 23 December, 10,146 checked objects passed and none failed. The one open function was not in that list, because only finished work goes in. The goal was 3,126,055 bytes:

| Part | Size in bytes | Done |
|---|---:|---:|
| C++ that the game uses | 2,651,362 | 99.986 % |
| Unused C++ | 160,408 | 100 % |
| Hand-written assembly | 274,317 | 100 % |
| Jump tables and similar data | 39,968 | 100 % |
| **Whole goal** | **3,126,055** | **99.988 %** |

The C and C++ run-time libraries are outside the goal. They came with the compiler and were not written for the game.

The first plan expected years. It took 19 days, and we see three main reasons. The program repeats itself more than we knew. The compiler can be read like any other program. And a comparison with the original bytes tells an AI worker immediately whether it is wrong, as long as the comparison itself is right.

A matched program is not yet an understood one. So the next step was to read it. In one night, twenty groups of functions were read and named after what they do: about 9,800 of 10,031 functions now have a name and a line of description. Every new name went through the full build again, because in this compiler a name can change the machine code. The same reading gave the documents on the [engine](ENGINE.md), the [unused code](UNUSED.md), the [bugs](CODE_REVIEW.md) and the [game mechanics](mechanics/README.md). At that time nothing in them had been tried in the running game. Some source forms are still stand-ins, and some names of virtual functions are still numbers.

## All versions

On Christmas Day the maintainer brought an old copy of version 1.03, and the goal grew: every version of the program, from one source, chosen by a switch.

Version 1.19f was the start. For each older program a script found the functions that had not changed, 94 % or more in each step. The rest was compared, changed and compiled until the bytes of the old program came out. The day after, 1.03, 1.05, 1.07 and 1.19f were complete. [What changed between them](VERSIONS.md) is a page of its own.

The older versions also needed old programs that can be read. All of them are copy-protected. The patch to 1.05 carries almost the whole new program, but needs the old one for the rest, and only with 1.03 at hand could 1.05 be put together completely.

**The test without notes.** Five functions had resisted. Five fresh Opus workers each got one of them: the bytes, the compiler and a checker, and nothing of our source or our attempts. Three were solved, among them 4F3CE0, the last open function of 1.19f. The cause was at the start of the function, but the difference showed at its end. We had looked at the end. (The test was not strictly blind: two lines of general advice from our notes were visible to the workers.) A fourth function fell to a search with 24 variants in each compile.

**The last one.** One texture function of 1.18 held out for two more days. The constant 0 belongs into one register and ours landed in another. An outside solver traced the compiler and found the exact spot: two tests in a loop count as uses of that 0, and the compiler cuts its lifetime there. About 17,000 forms did not move it. A special test ran both machine codes on 25,000 generated texture caches: same results, same calls, same memory. We published it as the one exception.

Then we asked again, with better evidence: three solved relatives of the function, one of them from the same program. The answer came the same day. The function looks for a texture in the cache, then among the spare surfaces, and creates one if both fail. We had written the last step inside the second. It belongs after it. That is how most people would write it, and it changes no instruction except the registers. All three relatives match both ways, so they could not tell us. Our forms had varied the loop and the block where the difference showed, not the step after them.

## Does it run?

A match says that the bytes are right. It does not say that the source can be used for anything. So on Christmas Eve we gave it to clang, a modern compiler, and put the new functions into the original program, beside the old ones. The game started. The same day a small loader ran it on Linux without Wine, with a renderer of our own.

"It starts" is not much of a test either. So the loader learned to run the game without picture and sound, on a clock of its own, the same in every run. Then the original and the new program could be compared event by event.

**The match had hidden something.** Beaches were silent, and the Avatar sat down wrongly. The cause was in our source: in about 80 places an argument belonged to the outer of two nested calls, and we had given it to the inner one. The old compiler makes the same bytes from both texts. Only a second compiler could show the difference.

**To the end of the story.** On 26 December a script went from Earth to the good ending in 88 stages, in both programs, with the same result. It jumps between places and does not fight, so it is no replacement for a person who plays. On the way it met three crashes of the original that were not in our list. It also explained a known one: at a high frame rate, the rune and the relic of a cleansed shrine stay up in the sky and never come down. The physics code mistakes a very short step for standing still.

These four and other old faults can now be corrected, each by its own switch in a menu in the game. The matched source keeps them all. More in [the Linux port](LINUX_PORT.md).
