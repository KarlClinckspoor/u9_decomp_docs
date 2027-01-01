# How the program changed: 1.03 to 1.19f

*Ultima IX* was finished in a hurry and repaired in public. Between 2 November 1999 and 31 January 2000 its program was built at least five times in versions that still exist. All five have now been decompiled into one source tree, where a switch chooses the version. Since 1 January 2027 the Japanese version is the sixth. Every difference between them stands side by side in that source, so we can read what the programmers changed, not only what the patch notes say.

This page describes what we found in the program itself. Texts, maps and other data files were not compared, and many quest repairs are probably there. "Fixes" below means what the code does differently; few of these changes were tried in the running game.

## The versions

| Version | Built | Functions and tables checked |
|---|---|---:|
| 1.03, the oldest we have | 2 November 1999 | 9,943 |
| 1.05 | 20 November 1999 | 9,950 |
| 1.07 | 18 December 1999 | 10,016 |
| 1.18 | 24 January 2000 | 10,175 |
| 1.19f, unofficial | 31 January 2000 | 10,147 |
| Japanese, made from 1.18 | date not kept | 10,197 |

All of them are identical to the original.

## How much changed

| Step | Days | Unchanged functions | Changed code | Only numbers or order | New | Gone |
|---|---:|---:|---:|---:|---:|---:|
| 1.03 → 1.05 | 18 | 10,282 | 91 | 92 | 12 | 7 |
| 1.05 → 1.07 | 28 | 9,867 | 224 | 288 | 127 | 66 |
| 1.07 → 1.18 | 37 | 9,924 | 262 | 284 | 212 | 61 |
| 1.18 → 1.19f | 7 | 10,497 | 38 | 100 | 4 | 32 |

"Only numbers or order" is mostly the echo of another change: when a class gets one more field, every function that uses the fields behind it has other offsets. One such shift in a renderer class explains most of that column in the last step.

In each step at least 94 % of the older version's functions stayed the same. These counts are higher than those in the first table, because the comparison also covers the C run-time library and other functions outside the goal. The hand-written inner loops of the software renderer (256,816 bytes) are not in this table; they never changed at all.

## 1.03 → 1.05: the first repairs

**Spells that hardly lasted.** In 1.03 several spells cast from an item ended after 10 seconds, whatever they were. 1.05 gives each its own time: Day two minutes, Light five minutes, Mana Breath one minute, Wizard Eye 30 seconds. Acid Rain went from 5 to 30 seconds.

**Locked quests.** Several conversations were repaired:

- Raven has the most changes. 1.05 checks more story flags before she offers something, and skips to another part of the talk when a step is already done.
- Rupert counted the Blackrock as one stack of an item; 1.05 takes the three pieces one by one.
- Lord British offered a reply about Yew at all times; now it depends on the story.
- Raliegh trained archery by looking only at dexterity; now the skill counts too.

**Fighting oneself.** The check "may this attacker hurt this victim?" now lets damage through when attacker and victim are the same.

**Darker nights, clearer water.** From 1.05 on the fog fades to black between 16:30 and 18:30 and becomes light again between 5:30 and 7:30. The view under water is clearer: the fog is thinner and the color laid over the picture is more transparent. In poison this is so only on underground maps.

**DirectX 6 gets a memory.** 1.03 sent every drawing state to the graphics card again each time and drew solid polygons at once. 1.05 can remember what the card already knows, and can collect polygons by material before drawing. Both depend on one switch, so the old way stayed in the program.

**Small ones.** Mages can be told to stand still. Archers now find three kinds of torch for a burning arrow, not one. Arrows are counted in the quiver, not in the backpack. The window is never smaller than 640 × 480. A bag, backpack or belt that holds more items than it has places no longer crashes the game: the rest goes elsewhere or on the ground.

## 1.05 → 1.07: spells, creatures and the mouse

**A cast that could hang.** This is the clearest repair of the whole series. A spell plays an animation and goes on when the animation reports back. In 1.05 no spell asks whether the animation started at all. If it did not, nothing reported back. 1.07 makes the function answer yes or no, and about a dozen spells go on at once if the answer is no.

**Gifts that never ended.** In 1.05, Castro and Marek raised the maximum mana every time the player reached that part of the talk. 1.07 sets a story flag, so it happens only once. A ring or another item that raises mana also gave five points of *current* mana when put on and took them when taken off; now it only changes the limit.

**Dying twice.** 1.05 started the "you are dead" process without checking whether one was already running. 1.07 keeps track of it.

**Creatures.**

- A wolf that is hit now looks further for 20 seconds: up to 1.5 times the distance of the attacker. Before, one could shoot it from outside its range. 1.18 added the case that no attacker is known; the range is then four times as large.
- The giant rat was largely rewritten.
- One kind of demon is excepted from fading in, helpers and invulnerability.
- Some characters are no longer counted as friend or enemy at all.

**The mouse from the keyboard.** Six new commands move the pointer and press its buttons. Two more, `flush_music` and `flush_spells`, end the music or the spells that are running. They were probably a way out when something got stuck.

**A new DirectX 6 renderer.** It was rebuilt around batches of vertices. 1.07 also stopped waiting for the screen after each picture.

**And more:** the fog no longer sends the same color again and again; the rain begins higher up; Amoranth no longer goes on to the lines about the found candle before it is found; creatures drop no gold when the Avatar cannot carry more.

## 1.07 → 1.18: DirectX 7 and a hunt for lost memory

The biggest step, with 212 new functions.

**A second Direct3D renderer.** Most of the new code is a renderer for DirectX 7. It can draw a whole mesh in one call; the other renderers refuse, and the mesh is drawn triangle by triangle. The renderer for DirectX 6 stayed as a fallback. The window for the movies was largely rewritten, and sound effects got a cache in memory.

**Memory.** We don't know how the leaks were found, but it looks as if somebody used a leak detector. Up to 1.07 the program forgot to free, among other things:

- the main window object, the running-spell list and the lists of bones in animation control;
- five of the six appearances each time the Avatar changed armor;
- the text of message windows, of journal entries and of each trader's price list;
- pictures made in memory for the landscape when no slot was free.

All of these are freed in 1.18. A mesh that is no longer used is now kept for some frames, where 1.07 freed it at once.

**Wrong only sometimes.** Some repairs are one line long:

- When two bodies touched, the list of their touching faces lost entries, because one pointer was not moved on. That made collisions unreliable.
- The test whether an address lies in the memory pool was the wrong way round, and used a size that was never set.
- Loading a saved game collected the people of the Avatar's map 256 times, instead of those of each of the 256 maps once.
- Small textures were meant to keep full detail; the next line overwrote the value.

**The Guardian could be charmed.** In 1.07 the Charm spell works on the final enemy. 1.18 forbids it twice, in the check before the spell and in the effect.

**Goods and words.** With Bakura, Batista, Keagan, Laszlo and Raven, goods changed hands before the line was spoken. 1.18 lets them speak first.

**Ships and platforms.** Moving platforms got proper handling of what stands on them. Six more kinds of creatures, mostly small ones such as butterflies, dragonflies and small rats, are no longer carried along, and a person who boards is lifted onto the deck.

**Other changes.** Demons answer the loss of a helper at once. The colors of 256-color pictures are now right on 15-bit screens too. While a container is open, creatures of 1.07 did not choose the Avatar as a target; from 1.18 on they do.

**One step back.** The landscape looks for a ready-made texture by a number computed from the place. 1.18 changed the calculation in one place and not in the other, so the search misses or finds another piece of land. It is still so in 1.19f. We saw it by comparing the versions; what it does to the picture has not been tried.

## 1.18 → 1.19f: one week

1.19f was not an official patch, but it is not the work of outsiders with a hex editor either: classes changed, and everything was compiled again from source.

**The limit of 2,048 objects.** The program refers to objects through a table. The table had 2,048 places. Up to 1.07 the program does not notice when it is full and goes on with wrong data. 1.18 notices, shows a message about too many nearby items and ends the game. In 1.19f the table grows by 256 places when needed, and a saved game may bring a table of any size.

**Starting without DirectX 7.** 1.18 names a DirectX 7 function in its list of imports. Without DirectX 7, Windows cannot start such a program at all, not even on a computer with a Glide card. 1.19f loads the library at run time and looks for the function there.

**The mouse.** Two commands raise and lower its sensitivity. In 1.18 the table has an older command in that place. It was named after the walking speed, but it changed the speed of the mouse too.

**The rest.** Mana Breath survives the change of a map, as other spells already did. Glide releases its textures when the player switches to another program. Two places that lost memory when textures were made are closed.

**Tidied away.** Four windows for the developers were in the program up to 1.18: lists of the active characters, their activities and the travellers on the roads, and a count of the used places in the object table. They are gone in 1.19f.

## The Japanese version

This one is no later step in the series but a branch: it is 1.18 with 78 changed functions and about 20 new ones. The other 10,562 are the same.

**Letters drawn by Windows.** The European versions keep a picture of every letter in a game file. Japanese needs thousands, so this version asks Windows to draw a letter the first time it is needed, with MS Gothic unless a settings file names another font. The result stays in memory and is written to a file at the end, so the next start is faster. Letters have soft edges in a few steps and a shadow.

**Text of two bytes.** In the encoding of that time (Shift-JIS) a letter takes one or two bytes. Measuring, drawing, editing and breaking lines had to learn this. A line may end after almost any letter, except that some signs may not begin a line and others may not end one; the program has a list for each.

**Small translations in the program.** Most texts are in data files. The clock and the sextant build theirs in the code, so these were rewritten.

**Two repairs that 1.19f does not have.** The name shown over an object goes away while an item is dragged. In one step of Randolas's talk, 1.18 and 1.19f go straight to the fight; the Japanese version runs his story trigger first.

**Places that were missed.** Two functions of the text input still treat a letter as one byte or mix up a letter and its address. Clicking into an input field may therefore go wrong. We read this in the code and have not tried it.

The program was not run. Its copy protection had been removed by others; we compared its calls to Windows with 1.18 and found no damage. Neither the program nor its texts are part of this project.

## What it says about how the game was made

- **The base was stable.** The only system that was replaced is the Direct3D renderer: rebuilt in 1.07, and written again for DirectX 7 in 1.18.
- **First the quests, then the crashes.** The early changes repair what players could see: talks, spells, creatures. From 1.18 on it is memory, limits and drivers.
- **Some problems took several tries.** The wolf's notice range and the full object table were each worked on in more than one version.
- **Old ways were kept.** Switches, fallbacks and unused functions of earlier attempts remain in later versions. That is why so much [unused code](UNUSED.md) is left.
- **Version numbers in saved games helped.** Wolves, torsoids and the underwater camera write a number with their data, so later versions still read older saves.


## How the comparison was made

The programs of 1.03 to 1.18 are copy-protected; how we came to readable copies is in the [story](STORY.md).

The Japanese program had lost its table of functions, so their limits were found with the help of 1.18.

The source of 1.19f was finished first. For each older version a script listed the functions that are the same; those needed no work. The others were changed until the original compiler produced the old program's bytes, with both forms in the source. Each version has its own build and its own check against the original. The tools are in `tools/ver*.py`; [TOOLING.md](TOOLING.md) describes them.

One gain was not expected: a difference between two versions often shows what a line was for. The mistakes above are clear only because a later version corrects them.
