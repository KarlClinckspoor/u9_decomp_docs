# How the program changed: 1.03 to 1.19f

*Ultima IX* was finished in a hurry and repaired in public. Between 2 November 1999 and 31 January 2000 its program was built at least five times in versions that still exist. All five have now been decompiled into one source tree, where a switch chooses the version. Every difference between them stands side by side in that source, so we can read what the programmers changed, not only what the patch notes say.

This page tells what we found. It describes the program only. Texts, maps and other data files were not compared, and many quest repairs are probably there. "Fixes" below means what the code does differently; few of these changes were tried in the running game.

## The versions

| Version | Built | Functions and tables checked | Identical |
|---|---|---:|---:|
| 1.03, the oldest we have | 2 November 1999 | 9,943 | all |
| 1.05 | 20 November 1999 | 9,950 | all |
| 1.07 | 18 December 1999 | 10,016 | all |
| 1.18 | 24 January 2000 | 10,175 | all but one |
| 1.19f, unofficial | 31 January 2000 | 10,147 | all |

The one exception is the function of 1.18 that looks up a texture for DirectX 7 (1,119 bytes). Ours has the same instructions apart from the choice of registers in one block. In a test with 25,000 generated texture caches it gave the same results, the same calls and the same memory as the original.

The version that GOG sells is 1.19f with about ten later edits made in the finished program. It is not a sixth build.

## How much changed

| Step | Days | Unchanged functions | Changed code | Only numbers or order | New | Gone |
|---|---:|---:|---:|---:|---:|---:|
| 1.03 → 1.05 | 18 | 10,282 | 91 | 92 | 12 | 7 |
| 1.05 → 1.07 | 28 | 9,867 | 224 | 288 | 127 | 66 |
| 1.07 → 1.18 | 37 | 9,924 | 262 | 284 | 212 | 61 |
| 1.18 → 1.19f | 7 | 10,497 | 38 | 100 | 4 | 32 |

"Only numbers or order" is mostly the echo of another change: when a class gets one more field, every function that uses the fields behind it has other offsets. One such shift in a renderer class explains most of that column in the last step.

At least 94 % of the functions are the same in each step. The hand-written inner loops of the software renderer, 256,816 bytes, never changed at all.

## 1.03 → 1.05: the first repairs

**Spells that hardly lasted.** In 1.03 several spells cast from an item ended after 10 seconds, whatever they were. 1.05 gives each its own time: Day two minutes, Light five minutes, Mana Breath one minute, Wizard Eye 30 seconds. Acid Rain went from 5 to 30 seconds.

**Locked quests.** Several conversations were repaired:

- Raven has the most changes. 1.05 asks for more story flags before she offers something, and leads to another part of the talk when a step was already done.
- Rupert counted the Blackrock as one stack of an item; 1.05 takes the three pieces one by one.
- Lord British offered a reply about Yew at all times; now it depends on the story.
- Raliegh trained archery by looking only at dexterity; now the skill counts too.

**Fighting oneself.** The check "may this attacker hurt this victim?" now lets damage through when attacker and victim are the same.

**Darker nights, quieter storms.** 1.05 takes away more of the light of the sky after sunset, thins the fog in one kind of weather and makes some weather effects more transparent.

**DirectX 6 gets a memory.** 1.03 sent every drawing state to the graphics card again each time and drew solid polygons at once. 1.05 can remember what the card already knows, and can collect polygons by material before drawing. Both hang on one switch, so the old way stayed in the program.

**Small ones.** Mages can be told to stand still. The archer finds a second kind of torch. Arrows are looked for in the quiver, not in the backpack. The window is never smaller than 640 × 480.

## 1.05 → 1.07: spells, creatures and the mouse

**A cast that could hang.** This is the clearest repair of the whole series. A spell plays an animation and goes on when the animation reports back. In 1.05 no spell asks whether the animation started at all. If it did not, nothing reported back. 1.07 makes the function answer yes or no, and about a dozen spells got a second way that goes on at once.

**Gifts that never ended.** In 1.05, Castro and Marek raised the largest mana each time that part of the talk was reached. 1.07 remembers it with a story flag. A ring or another item that raises mana also gave five points of *current* mana when put on and took them when taken off; now it only changes the limit.

**Dying twice.** 1.05 started the "you are dead" process without looking whether one was running. 1.07 keeps track of it.

**Creatures.**

- A wolf that is hit from far away notices more for 20 seconds. Before, one could shoot it from outside its range. 1.18 changed the calculation again, so that the range depends on where the attacker stands.
- The giant rat was largely rewritten.
- One kind of demon is excepted from fading in, helpers and invulnerability.
- Some characters are no longer counted as friend or enemy at all.

**The mouse from the keyboard.** Six new commands move the pointer and press its buttons. Two more, `flush_music` and `flush_spells`, end the music or the spells that are running. We take them for a way out when something got stuck.

**A new DirectX 6 renderer.** It was rebuilt around batches of vertices. 1.07 also stopped waiting for the screen after each picture.

**And more:** the fog no longer sends the same color again and again; the rain begins higher up; Amoranth's talk had run on into lines about a candle that was not found yet; gold is not dropped for an Avatar who cannot carry more.

## 1.07 → 1.18: DirectX 7 and a hunt for lost memory

The biggest step, with 212 new functions.

**A second Direct3D renderer.** Most of the new code is a renderer for DirectX 7. The one for DirectX 6 stayed as a fallback. It also got a direct way to draw a whole mesh, which every renderer may use or refuse. The window for the movies was largely rewritten, and sound effects got a cache in memory.

**Memory.** Nobody can say how it was found, but the result reads like the work of somebody with a leak detector. Up to 1.07 the program forgot to free, among other things:

- the main window object, the running-spell list and the lists of bones in animation control;
- five of the six appearances each time the Avatar changed armor;
- the text of message windows, of journal entries and of each trader's price list;
- pictures made in memory for the landscape when no slot was free.

All of these are freed in 1.18. A mesh that is no longer used is now kept for some frames, where 1.07 freed it at once.

**Wrong only sometimes.** Some repairs are one line long:

- The list of faces that two touching bodies share lost entries, because one pointer was not moved on. That made collisions unreliable.
- The memory pool compared an address the wrong way round, with a field that was never set.
- Loading a saved game collected the people of the Avatar's map 256 times, and not those of each of the 256 maps once.
- Small textures were meant to keep full detail; the next line overwrote the value.

**The Guardian could be charmed.** In 1.07 the Charm spell works on the final enemy. 1.18 forbids it twice, in the check before the spell and in the effect.

**Goods and words.** Bakura, Batista, Keagan, Laszlo and Raven handed over their goods before saying the line. 1.18 lets them speak first.

**Ships and platforms.** Moving platforms got proper handling of what stands on them. Six kinds of objects are no longer carried along, and a rider is lifted onto the deck.

**Other changes.** Demons answer the loss of a helper at once. The program reads 15-bit screens correctly. While a container is open, creatures of 1.07 did not choose the Avatar as a target; from 1.18 on they do.

**One step back.** The landscape looks for a ready-made texture by a number computed from the place. 1.18 changed the calculation in one place and not in the other, so the search misses or finds another piece of land. It is still so in 1.19f. We saw it by comparing the versions; what it does to the picture has not been tried.

## 1.18 → 1.19f: one week

1.19f was not an official patch, but the code is no work of outsiders with a hex editor: classes changed, and everything was compiled again from source.

**The limit of 2,048 objects.** The program refers to objects through a table. It had 2,048 places, and its story takes three versions. 1.07 does not notice when it is full and goes on with wrong data. 1.18 notices, shows a message about too many nearby items and ends the game. In 1.19f the table grows by 256 places when needed, and a saved game may bring a table of any size.

**Starting without DirectX 7.** 1.18 names a DirectX 7 function in its list of imports. Without DirectX 7, Windows cannot start such a program at all, not even for a Glide card. 1.19f loads the library at run time and looks for the function there.

**The mouse.** Two commands raise and lower its sensitivity. In 1.18 the table of commands has another one in that place: change the walking speed.

**The rest.** Mana Breath survives the change of a map, as other spells already did. Glide releases its textures when the player switches to another program. Two places that lost memory when textures were made are closed.

**Tidied away.** Three windows for the developers, with lists of characters, their activities and their routes, were in the program up to 1.18. They are gone in 1.19f.

## What it says about how the game was made

- **The base was stable.** No version throws a system away except the Direct3D renderer: rebuilt in 1.07, and written again for DirectX 7 in 1.18.
- **First the quests, then the crashes.** The early changes repair what players could see: talks, spells, creatures. From 1.18 on it is memory, limits and drivers.
- **Some problems took several tries.** The full object table was overlooked, then reported, then solved. The wolf's notice range was changed twice.
- **Old ways were kept.** Switches, fallbacks and unused functions of earlier attempts remain in later versions. That is why so much [unused code](UNUSED.md) is left.
- **Version numbers in saved games helped.** Wolves, torsoids and the underwater camera write a number with their data, so later versions still read older saves.

Many weak spots stayed to the end; the [code review](CODE_REVIEW.md) lists them for 1.19f.

## How the comparison was made

The programs of 1.03 to 1.18 are copy-protected: the real program is encrypted. We worked only on copies for reading. 1.05 was put together from 1.03 and the contents of the official patch, because no other copy was found.

The source of 1.19f was finished first. For each older version a script lists which functions are the same, and those need no work. The others were changed until the original compiler produced the old program's bytes, with both forms in the source. Each version has its own build and its own check against the original. The tools are in `tools/ver*.py`; [TOOLING.md](TOOLING.md) describes the rest.

One gain was not expected: a difference between two versions often shows what a line was for. The mistakes above are clear only because a later version corrects them.
