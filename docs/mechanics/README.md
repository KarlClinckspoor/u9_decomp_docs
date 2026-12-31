# Ultima IX game mechanics

How Ultima IX: Ascension works, read out of the GOG `u9.exe` (4,593,152 bytes, SHA-256 `83915175...`) and cross-checked
against the game data. These documents describe; they do not contain decompiled code. How the program itself is built is in
[`../ENGINE.md`](../ENGINE.md), what lies unused in it in [`../UNUSED.md`](../UNUSED.md). The low-level findings
(file formats, combat tables, dialogue files) are in [`../EXE-RESEARCH.md`](../EXE-RESEARCH.md).

## Documents

| File | What it covers |
|---|---|
| [combat.md](combat.md) | A fight from start to end: choice of target, attack modes, when a blow counts, blocking, the damage formula, bows, poison, death |
| [avatar-progression.md](avatar-progression.md) | The Avatar's growth: attributes, health and mana, skills and trainers, armour, recovery, breath, the start character file |
| [spells.md](spells.md) | The magic system: every spell with number, circle, cost and damage, how spells are cast, damage and resistance, how creatures cast |
| [rituals-and-alchemy.md](rituals-and-alchemy.md) | Reagents, binding spells, the nine rituals, potions and the alchemy lab, shrines, moongates, fountains |
| [items-and-use.md](items-and-use.md) | What things do when used: carrying, trade, food, light, containers, doors and keys, levers, traps; the table of all object properties |
| [economy.md](economy.md) | Gold and its limit, all shops with goods and prices, what traders pay, donations and tolls, what can be earned |
| [quests-and-characters.md](quests-and-characters.md) | **Spoilers.** Story flags, the eight virtue quests, the story line, Raven's ship, goodness, the endings, a table of all characters |
| [enemy-ai.md](enemy-ai.md) | Creatures and people as opponents: what they notice, whom they attack, how each kind fights |
| [loot-and-spawning.md](loot-and-spawning.md) | What creatures leave behind, monster generators, areas that fill themselves, things that grow back |
| [npc-schedules.md](npc-schedules.md) | Daily life: the schedule file, travel between places, what people do with their time |
| [npc-movement.md](npc-movement.md) | How bodies move and find their way: steps, climbing, swimming, path search, the road network |
| [world.md](world.md) | Clock, day and night, moons, weather, water, falling, platforms, the ship, sleep, changing maps |

## Conventions

* **Names.** A function is written `Class::Name` or `Name`, followed by its address: `SpellManager::CastSpell` (5ED950). Most names are ours,
  chosen from what the code does. A few come from texts inside the program.
* **Addresses** are virtual addresses as the program sees them, in hexadecimal, sometimes with `0x` in front. Offsets such as "+0x54" are bytes inside the
  structure named in the sentence.
* **NPC record** means one record of 316 bytes for a person or creature; record 0 is the Avatar's. **Kind** is the number at +0x44 of it, which decides the behavior.
* **Type** is the number of a kind of object, **property** a numbered value attached to one object, **story flag** a number the game remembers for the
  story ([explained here](quests-and-characters.md#2-story-flags-and-where-they-live)).
* **random(a, b)** is a whole number from a to b, all about equally likely (`Random_Range` (5E88A0)). Once in 32,768 calls it gives b + 1.
* **Units.** Times are real time unless the text says game time. One minute of game time is 9000 clock units, which is 9 seconds. Distances are world units: 128 are one terrain tile, 64 are meant as one metre.
* **Confidence.** **[H]** read directly in code or data at the address given; **[M]** read, but the meaning is inferred; **[L]** a guess. A tag at the end of a paragraph holds for all of it. A statement that names its function and has no tag was read directly there. *(unsure)* and *(inference)* mark single statements in some documents.
* **What was tried.** These pages were written from the code. Since then a script has gone through the main story, in
  the original and in our clang build ([Linux port](../LINUX_PORT.md)), and single faults were tried in the clang build;
  where that is so, the text says it. Everything else was not tried in the running game. Treat every **[M]** and **[L]**
  as open.

## Still worth writing

1. **Effects and particles**: the large switch that builds the effects of spells and creatures, and the particle classes. A first overview is in
   [`../ENGINE.md`](../ENGINE.md#16-particle-effects).
2. **The conversation engine**: how a talk is played (voice, gestures, camera, choices). The outline is in [`../ENGINE.md`](../ENGINE.md#18-conversations-and-speech); what the
   people do with it is in [quests-and-characters.md](quests-and-characters.md).
3. **The dungeons one by one**: which map number is which place, and what the scripts of each puzzle do. So far only the scripts that touch the story have been read.
