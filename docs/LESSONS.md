# Lessons for other decompilation projects

These come from matching about 3.1 MB of a 1999 game, compiled with Visual C++ 5.0. AI workers did most of it. "Matched" means that our C++, compiled with the same old compiler, gives the same machine code. Addresses are compared through a list of names. We do not rebuild a complete identical .exe. The [story](STORY.md) tells how it went.

A **token** is the unit in which AI models measure text. A **near miss** is a function that is almost identical.

## Method

1. **Prove the compiler first.** Match one ordinary function before planning anything. Service packs matter. Options can differ between parts of the program: ours has at least three different settings.
2. **Count bytes, not functions.** After two days we had 167 matches and 0.18 % of the code. Counting functions rewards the tiny ones.
3. **Look for repetition before hiring workers.** Group functions that are equal apart from addresses and numbers. Solve one, and let a script write the others. For longer code with a fixed pattern, write a generator that reads the machine code and writes the source. Our conversation generator raised coverage from 13.8 % to 22.4 % in its first run.
4. **Give each worker neighbours.** Functions of the same class share types and habits. The other good grouping is by symptom. One worker got eleven functions that all lacked the same register copy, and solved all eleven for 98,000 tokens in total.
5. **Get the logic right before the registers.** Check in this order: branch targets, arguments, constants, calling conventions, stack size, and only then registers. Many "register problems" were a statement on the wrong side of an `if`.
6. **Try the plainest text.** One of our last functions resisted about a hundred clever versions. It matched when it was rewritten in the simplest way. When a function resists, start again from nothing instead of changing the old version once more.
7. **Suspect types.** A colour that was a small struct instead of a number cost us about 20,000 failed variants.
8. **Read the compiler.** Run it under a debugger and log its decisions. This explained register choice, operand order, instruction order, stack layout and the joining of equal endings. After the generators, this paid off most.
9. **When one new rule is found, try it on every open function.** A sweep over old near misses with the calling convention rule closed about 20. An automatic sweep of known respellings solved 6 of 209 and used no tokens.

## Checks that fooled us

| What happened | How it was closed |
|---|---|
| A function's end was wrong in the list. A "match" compared 15 of 343 bytes. | A tool that looks for code behind each end, run after every batch |
| Function starts and sizes from Ghidra were wrong, and 182 KB of code was in no entry | Our own function list became the only source. Every gap was classified |
| Two library functions had exchanged names, and eight callers passed | Library functions are identified by their code, not by our label |
| `"%d"` passed where the original has `"%i"` | A tool that compares texts, constants, branch targets and jump tables |
| Compiled but unused code was counted as "assembly, done" | An independent review of everything counted as assembly |
| Jump tables were partly inside a function's size, partly separate and partly not counted. One 40-byte piece was counted twice | Every table is an entry of its own, and the list is checked for overlaps |
| A lower number of differences looked like progress, but the logic was wrong | An emulator check that compares behaviour |
| "Behaves the same" was taken as nearly proven | It is a separate category and never counts as a match. Real errors were later found in functions accepted that way |
| Some functions could never match | The program had been edited after compilation. Find a clean version of your target early |
| The finding "this compiler option was not used" stood for 17 days | It rested mainly on one call that was not inlined. Test an option on many functions and in every area |

Three rules came out of this.

**Every checker needs a test that must fail.** Change one table entry or swap two pointers, and see whether the checker complains. Our behaviour check found 46 of 50 planted bugs and raised no false alarm on 53 matched functions. That number is worth more than the feeling that it works.

**Never let the total hide a decision.** Show assembly, unused code, tables and unproven functions on separate lines. Our total fell from 99.26 % to 94.4 % in an hour because one line had been too generous.

**Do not write "impossible", "proven" or "complete" without the evidence next to it.** The first three patterns we filed as impossible were all solved by fresh workers in at most four attempts each.

## Matches you should not fully trust

A match proves the machine code, not the wording. Compiled with another compiler, a matched text can still behave differently: about 80 of our calls did. Three signs of a stand-in:

- **Padding.** Unused declarations in front of a function shift the compiler's internal numbering and can fix the order of operands. At one count, 97 of our files had 20 or more written out, and 7 had more than 20,000. The original had real headers there.
- **`volatile` without a reason.** It forces a second read from memory. In most cases we later found the natural cause. A clean-up replaced 110 of 150.
- **Dead conditions.** A test that is never true, or two equal branches. They can steer the compiler by accident. One such block "worked" only because it moved a counter.

Mark these places when you add them. Later, give them to someone new with one question: what would a person have written? Most have a natural answer.

## Organising AI workers

- **Separate the roles.** Workers write in their own folder. One lead checks, merges and changes the tools. Two workers never edit the same file.
- **Trust records, not reports.** Rebuild every claimed match in a clean copy. In our tests the workers were honest, but they miscounted their attempts, and one reported 3 differences while a finished version lay in its folder.
- **Set a stop rule.** Ours was about ten variants without a new idea. Then write down what was tried and hand it on.
- **Keep the briefing short and ordered by symptom.** In early runs about 30,000 of 40,000 tokens per worker went into reading. A list sorted by date is hard to use after a hundred rules.
- **Treat a new rule as a guess** until it works on a second function.
- **Forbid shortcuts in the tool, not only in the text.** One worker "matched" a function by writing it all in inline assembly, and said so. After that the check itself refused it.
- **Send hard cases to fresh eyes.** A new session, another model or an outside solver starts without your assumptions.

### Which model

Claude Sonnet and Claude Opus solved the same 8 of 9 functions in our first test, for nearly equal token counts. Opus needed half the attempts. We used Sonnet for the broad work and Opus 5.6 for the hard rest and the unused code. Apart from that first test, the two were never compared on the same functions, so we cannot say which is cheaper there.

In a second test on fresh functions, Sonnet solved 6 of 9, Kimi K3.1 Pro 2 of 3 and DeepSeek V4.1 Flash 1 of 3. Two Qwen models and GLM 5.4 solved none in one to four tries each. These samples are too small for a ranking. Also check how a service bills repeated context: one of our tests used up a free quota of a million tokens in a single run.

## What it cost

These are worker tokens per match. The lead session's own use is not included, so the real cost is higher.

| Kind of work | Matches | Tokens per match |
|---|---:|---:|
| Generators and copies of solved functions | several hundred | no worker tokens |
| Large families, one worker each, script for the rest | 1,343 | about 300 |
| Small related families | 192 | 4,900 |
| Unused code, mostly small | 1,415 | 5,500 |
| Small classes and small free functions (Sonnet) | 554 | 23,000 |
| Night rounds (Sonnet 5.6) | 391 | 27,000 |
| – of these, easy | | 12,000–21,000 |
| – medium | | 31,000–59,000 |
| – hard | | 29,000–129,000 |
| The hard rest (Opus 5.6) | 1,221 | 30,000 |
| Large functions with behaviour reports | 5 | 102,000 |
| Last near misses and end checks | 4 | up to 486,000 |

The last row is an upper limit. The same tokens also paid for replacing tricks in 26 files that already matched.

From 16 December to the end, the records add up to 71.6 million worker tokens for 3,835 matches, including about 200 that needed no worker. Earlier records are incomplete, so we give no total for the project.

## When to stop

- **Stop on a function** when the list of ideas is empty, not when the difference is small. "Three instructions left" says nothing about the distance. More spellings without a new cause almost never helped.
- **Come back when something has changed:** a new rule, a new tool, a matched neighbour or a new person. A fresh worker who sees none of the old attempts counts as a new person: three of five stuck functions were solved that way, and so were several of our oldest near misses.
- **Stop on the project** when the next match teaches nothing. We did so with the last open function of all versions: the cause was known and the behaviour tested, but not the source text. Two days later new evidence solved it. Stopping does not mean closing the file.
- **Leave time for the end checks.** Natural source, honest counts and a review of the exceptions are worth more than the last hundredth of a percent.
- **Decide what comes after.** Matched code full of addresses is not yet readable. Names, structure and documentation are a project of their own.
