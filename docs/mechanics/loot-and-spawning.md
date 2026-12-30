# Ultima IX: loot and spawning

What creatures leave behind when they die, and how creatures and things get into the world of Ultima IX: Ascension. It
is read from the decompiled `u9.exe` and from the shipped data. It was not tried in the running game. See
[README.md](README.md) for the conventions and [enemy-ai.md](enemy-ai.md) for how the creatures behave.

Functions are named `Class::Function` (address). Tags: **[H]** read directly at the address given; **[M]** read, but the
meaning is inferred; **[L]** a guess. Units: 128 world units are one terrain tile; one "chunk" is a square of 1024 units, the
piece in which the world is loaded. An **object flag** is a bit in the flags of a placed object, a **property** a numbered
value attached to it.

Contents
1. [The short version](#1-the-short-version)
2. [What happens at a death](#2-what-happens-at-a-death)
3. [The loot table](#3-the-loot-table)
4. [Creatures with an ending of their own](#4-creatures-with-an-ending-of-their-own)
5. [Placed creatures](#5-placed-creatures)
6. [Monster generators](#6-monster-generators)
7. [Areas that fill themselves](#7-areas-that-fill-themselves)
8. [Things that grow back](#8-things-that-grow-back)
9. [How many creatures at once](#9-how-many-creatures-at-once)
10. [Data or code](#10-data-or-code)

---

## 1. The short version

* A dead creature drops everything it carried. In addition 42 kinds of creature have a line in a loot table with a chance
  for each thing. **[H]**
* The Avatar gets no gold from the table once the purse is full (9999). **[H]**
* New monsters come from three sources: **generators** (one monster at a fixed place), **areas** (random animals and monsters in
  the open country), and other creatures (demons, liches, creeper plants, zombies, skeleton bones). **[H]**
* Generators and areas work **only when a piece of the world is loaded**. Nothing appears while you stand still. Walk
  away far enough and come back, and they roll again. **[H]**
* At most 159 nameless creatures can exist at the same time. **[H]**

---

## 2. What happens at a death

`AI_Base::OnDeath` (43F0F0) **[H]**:

1. The creature is marked as dead (record +0x48 bit 0x20).
2. **Everything it carries falls to the ground**, weapons included. Things with object flag 0x80 are deleted instead.
3. The creature number is looked up in the loot table: `Loot_DropForCreature` (546610).

Most bodies then fade out. Many creatures leave blood, a skull or entrails (type EAF) as well. Entrails are more than
decoration: vultures eat them. `AI_Base::SpawnDeathDebris` (43D700) **[H]**

A standard weapon that the game made for an unarmed fighter ([enemy-ai.md](enemy-ai.md#7-people-and-other-weapon-users)) is a
real object in its inventory, so it falls too. **[M]** Skeletons are the exception: see [section 4](#4-creatures-with-an-ending-of-their-own).

---

## 3. The loot table

The table is in the program, at data address 790D50: 42 creatures, up to eight entries each. `Loot_DropForCreature`
(546610) **[H]**:

* Each entry is rolled separately: it drops if a random number from 1 to 100 is not higher than its chance. So one body can give everything or nothing.
* The line belongs to the **creature number**, not to the kind. A named goblin with a number of its own gives nothing from the table.
* Things fall 30 units north, south, east or west of the body.
* Gold is one pile. Its look depends on the amount: 1, up to 5, up to 20, up to 50, more.
* If the Avatar has no room for gold, the gold entry is skipped (`Gold_GetAvatarRoom`, 4AD430).

Numbers without a percent sign mean "always".

### People

| creature | gold | other things |
|---|---|---|
| Bandit 19 | 5-15 | short sword |
| Pirate 15 | 80 %: 25-40 | bracelet 30 % |
| Thug 288 | 95 %: 20-35 | |
| Generic Ninja 44 | 90 %: 50-75 | staff 80 % |
| Generic Robinhood 50 | 50 %: 30-60 | novice bow 80 %; 10-20 arrows 90 % |
| Generic Mage 76 | 95 %: 25-60 | 40 %: one scroll of Fireball, Light Heal, Lightning Bolt, Charm, Summon Undead or Freeze |
| Minoc guard 81 | 95 %: 50-100 | |
| Wyrmguard 332 | 40-100 | broadsword 20 % |
| Brute 207 | 90 %: 50-80 | 10 %: a leather piece (arms, gauntlets or leggings) |

### Goblins

| creature | gold | other things |
|---|---|---|
| Goblin Grunt 192 | 10-25 | leather piece 5 % |
| Goblin Captain 34 | 150-200 | battleaxe 70 % |
| Goblin Commander 17 | | scrolls: Lightning Bolt 60 %, Fireball 50 %, Meteorite 30 % |

### Beasts

| creature | gold | other things |
|---|---|---|
| Giant Bat 193, Vulture 187 | 1-10 | |
| Vampire Bat 35 | 20-35 | blood moss 30 % |
| Giant Rat 194, Small Spider 158 | 5-10 | |
| Giant Spider 242 | 90 %: 30-50 | spider silk 50 % |
| Phase Spider 195 | 120-200 | black pearl 30 % |
| Wolf 198 | 90 %: 10-30 | |
| Arctic Wolf 152 | 85 %: 40-80 | |
| Hellhound 47 | | ruby 90 %, sulphurous ash 30 % |
| Ice Hound 46 | | sapphire 80 %, ginseng 30 % |
| Crusty 142 | 95 %: 75-100 | 5 % each: a skull or bone, a leather piece, a chain piece, a plate piece |

### Undead

| creature | gold | other things |
|---|---|---|
| Leggy 204 | | rotten cabbage; amethyst 60 % |
| Torsoid 205 | | rotten cabbage; ruby 50 % |
| ghosts 66, 69 | 90 %: 100-150 | black potion 25 % |
| spirit 210 | | black potion 90 % |
| Liche 300 | 80 %: 150-250 (marked as not drawn, so you may not see it **[M]**) | scrolls: Lightning Bolt 90 %, Invisibility 60 % |

### Demons, gargoyles, dragons

| creature | gold | other things |
|---|---|---|
| Demon 184, Bloated Demon 33, Stone Demon 134 | 300-600 | |
| Slasher Demon 130 | 250-500 | |
| Gazer 202 | 200-300 | scroll of Fireball 55 % |
| gargoyle drone 220 | | 1-3 topaz 90 %; amethyst 60 % |
| drone 137 (Terfin) | | plate piece 35 % |
| Winged Gargoyle 16 | | 1-3 amethyst 80 %; ruby 50 %; 50 %: one scroll of Fireball, Light Heal or Crystal Barrier |
| Terfin Winged Gargoyle 56 | | scrolls: Fireball 80 %, Ring of Fire 70 %, Full Heal 50 %, Inferno 10 % |
| dragons 149, 212, 326 | 500-750 | topaz 90 %, amethyst 80 %, ruby 70 %, sapphire 60 %, emerald 50 %, diamond 40 % |

**Not in the table:** Skeleton, Zombie, Zhah, Chest Mimic, Creeper Plant, Sea Monster, fish, birds, goat, pig, dog, and all
people with a name. They give only what they carry, or what the next section says.

---

## 4. Creatures with an ending of their own

| creature | what is left | function |
|---|---|---|
| Chest Mimic | a real chest with 30-50 gold, amethyst 40 %, ruby 40 %, sapphire 20 % | `AI_ChestMimic::ReplaceWithChest` (436F60) **[H]** |
| Zombie | two living enemies, Leggy and Torsoid. The loot is theirs, so fight on | `AI_Zombie::SplitIntoParts` (5C14B0) **[H]** |
| Skeleton | eleven bones (types 71A to 724). What it wore or held is deleted, not dropped | `AI_Skeleton::OnDeath` (526350) **[H]** |
| Hellhound | two remains (types 10C2 and EAD) that fade in over 2 and 3 s | `AI_Hellhound::SpawnDeathObjects` (4B0240) **[H]** |

The chest of the mimic fades away: it gets a fade-out with a delay of 30 s when it is made. Take the things soon; they lie in the same
place but do not fade with it. **[M]** 436F60

### Skeletons that come back

A dead skeleton is not gone. The bone of the waist (type 724) has a handler for "object appears", and that starts the
return: `Usecode_StartSkeletonReform` (5E9770), `SkeletonReform::Run` (527210). **[H]**

1. It waits 15 to 30 s.
2. It looks for one free bone of each of the eleven types within 512 units: `SkeletonReform::CollectBones` (527500). Bones of
   different skeletons may be mixed. If a type is missing it tries again every 6 to 18 s.
3. The bones fly together. If one is taken or destroyed now, this attempt ends. A new one starts when the bone of the waist appears again, for example after its area is reloaded **[M]**.
4. A new Skeleton (creature 203) stands there, whatever kind of skeleton died.

**To prevent it, carry one bone away**, more than 512 units or into the backpack. **[M]** This follows from the code; it was not tried.
The new skeleton comes without the old equipment and makes itself a buckler and a broadsword. **[M]**

---

## 5. Placed creatures

Most creatures are simply placed in the map files (`runtime/nonfixed.*`). They appear when their chunk is loaded:
`ObjectStore::InstantiateChunk` (4C9F60). Properties of the placed object change the copy **[H]** (`NpcObjectTable::InitNpc`, 4F29D0):

| property | meaning |
|---|---|
| 0x10 | health |
| 0x42 | size |
| 0x43 | 1 or 0xFFFF: takes no part in fights |
| 0x44 | what it does in peace |
| 0x45 | notice range and field of view |
| 0x56 | hours of the day in which it exists: first minute in the low 16 bits, last minute in the high 16 bits |

The hours are tested only when the chunk is loaded: `ObjectStore::CreateInstance` (4CBD80). A span may cross midnight. **[H]** See
[npc-schedules.md](npc-schedules.md) for who uses this.

When the area is left, the health of a wounded creature is stored in its property 0x10. It is still wounded when you come back.
**[H]** `NpcObjectTable::ReleaseNpc` (4F3030)

---

## 6. Monster generators

A generator is an invisible object of type EDB. The shipped maps have **458 on 25 maps**; 27 of them are switched off. Most stand on
map 9 (Britannia).

Each time a generator appears, that is, when its chunk is loaded during play, it rolls **once**:
`Usecode_StartMonsterGenerator` (5E9C60), `MonsterGeneratorProcess::Run` (5E9A30). It does nothing while a saved game is
being loaded, nor when it has object flag 0x4000. **[H]**

| property | meaning |
|---|---|
| 0x80 | which monster (table below) |
| 0x81 | chance in percent; without it, never |
| 0x82 | largest number of this monster within 1900 units; without it, never |
| 0x83 | link number of the new monster, so its side in fights and a handle for scripts |

If the chance succeeds and there are fewer monsters of this type around than property 0x82 allows, one monster appears at the place of
the generator, if that place is free. It is a permanent object: it stays in the map until somebody kills it. **[H]**

Two details: giant rats get object flag 0x4000 (without it they do not chase on map 41), and ice hounds are made half transparent. **[H]**

### Monster numbers (table 785BE4)

The number is mostly the AI kind plus one. **[H]**

| no. | monster | no. | monster | no. | monster |
|---|---|---|---|---|---|
| 2 | Giant Bat | 22 | Small Rat | 42 | Brute |
| 3 | Vampire Bat | 23 | Skeleton | 43 | guard 302 |
| 4 | Vulture | 24 | Giant Spider | 44 | Pig |
| 5 | Crusty | 25 | Phase Spider | 45 | Ice Hound |
| 6 | Demon | 26, 27 | Wolf | 46 | Sea Monster |
| 7 | Slasher Demon | 28 | Hellhound | 47 | Liche |
| 8 | dragon | 29 | songbird | 48 | Leggy |
| 9 | Zombie | 30 | butterfly 87 | 49 | Torsoid |
| 10 | gargoyle drone 220 | 31 | Dog | 50 | Thug |
| 11 | Winged Gargoyle | 32 | Small Fish | 51 | none |
| 12 | Zhah | 33 | Predatory Fish | 52 | Fishschool |
| 13 | Gazer | 34 | Goat | 53 | Small Spider |
| 14 | spirit | 35 | peasant 85 | 54 | Pirate Ship |
| 15 | Goblin Grunt | 36 | Wyrmguard 332 | 55 | NPC Ship |
| 16 | Goblin Captain | 37 | Pirate 15 | 56 | Magic Dart |
| 17 | none | 38 | Bandit 19 | 57 | Guardian |
| 18 | Chest Mimic | 39 | Robinhood 50 | 58 | Wrong Guard |
| 19 | Door Mimic | 40 | Mage 76 | 59 | Dragonfly |
| 20 | Creeper Plant | 41 | Ninja 44 | 60, 61 | Swan, Chicken |
| 21 | Giant Rat | | | 62, 63 | ghost 66, guard 302 |

### What the shipped generators make (the most common monsters)

| monster | generators | monster | generators |
|---|---|---|---|
| Goblin Grunt | 48 | Hellhound | 17 |
| Giant Rat | 45 | Vulture | 16 |
| Crusty | 41 | Pirate | 16 |
| Skeleton | 33 | Zombie | 15 |
| Wolf | 22 | Small Spider | 14 |
| Ninja | 22 | Goblin Captain | 20 |
| Bandit | 18 | | |

The limit (0x82) is mostly 1 or 2, at most 5. Five generators have no monster number and never work; 413 give no link number.

---

## 7. Areas that fill themselves

`static/areas.flx` describes 74 areas. Thirteen of them spawn creatures. When a chunk becomes active during
play, each spawning area that contains the middle of the chunk gets **one try**: `AreaManager::SpawnForCell` (4135E0), called
by `ActiveChunk::ActiveChunk` (52A6D0). **[H]**

`Area::SpawnRandomObject` (413660) **[H]**:

* The try succeeds with the chance of the area plus one percent.
* The creature is chosen by weight.
* It stands at a random point of the chunk, on the ground, inside the area.
* It is **temporary**: when the chunk is unloaded it is deleted (`ObjectStore::UnloadChunk`, 4CB5F0). So an animal of the open country
  that you leave behind is gone, and another may stand there next time.
* There is no limit on the number in an area.

| area | map | chance set | creatures (weight) |
|---|---|---|---|
| 49 | 140 | 50 % | Goblin Grunt (2), wolf (1) |
| 54 | 9 | 80 % | Vulture |
| 56 | 9 | 45 % | Pirate |
| 57 | 9 | 80 % | butterfly 86 (2), songbird (1) |
| 62 | 9 | 30 % | Hellhound |
| 63 | 9 | 85 % | Giant Rat (2), Goblin Grunt (2) |
| 69 | 9 | 75 % | Bandit (2), wolf (1) |
| 70 | 9 | 65 % | wolf (1), Giant Rat (2) |
| 71 | 9 | 80 % | butterfly 103, Pig |
| 72 | 9 | 80 % | birds 328, 329 |
| 73 | 9 | 80 % | bird 329, butterfly 86 |
| 74 | 9 | 80 % | bird 327 |
| 75 | 9 | 90 % | Dog (1), bird 328 (2) |

---

## 8. Things that grow back

An object with **property 0x54** is a pattern. It is never seen itself. Each time its chunk is loaded during play, the game makes a copy at the
same point, unless an object of the same type still lies exactly there. So the thing comes back after you have taken it and gone away.
**[H]** `ObjectStore::InstantiateChunk` (4C9F60)

The shipped maps use this only eight times: two eggs and a brown egg on map 9, two barrels, a sulphurous ash and a black pearl on map 153, and a
Creeper Plant on map 63. Editors label the property "Regeneration"; it has nothing to do with health on placed objects. **[H]**

If a copy was only moved a little, it no longer lies "exactly there", and a second one appears at the next visit. **[M]**

---

## 9. How many creatures at once

The game has 512 NPC records. Records 0 to 351 are the persons and patterns of `NPC.FLX`. **Nameless creatures** (patterns, record +0x48
bit 0x800) are copied into a free record above that when they appear: `NpcObjectTable::InitNpc` (4F29D0). **[H]**

* Records 353 to 511 are used, so **159 at a time**. Record 352 is free too, but a comparison leaves it out.
* A creature beyond that number gets no record and no AI. Its picture is there, but it does nothing. **[M]**
* A copy also gets copies of the things its pattern carries: `NpcObjectTable::CopyTemplateInventory` (4F2EA0). **[H]**
* The record becomes free when the creature leaves the loaded area. **[H]** `NpcObjectTable::ReleaseNpc` (4F3030)

Other limits:

| who | limit | function |
|---|---|---|
| generator | property 0x82, within 1900 units | `MonsterGeneratorProcess::Run` (5E9A30) |
| Demon | one helper as a rule, 30 s between two calls | `AI_Demon::ChooseAttack` (4486A0) |
| Liche | three zombies | `AI_Liche::FindFreeMinionSlot` (4D57C0) |
| Creeper Plant | each plant makes one new plant; the new one can do it again | `AI_CreeperPlant::UpdateSpit` (441960) |

---

## 10. Data or code

| what | where | changeable without a patch |
|---|---|---|
| loot of a creature | table 790D50 in the program | no; but the same positions can be patched. Give the placed creature things to carry instead |
| what a creature carries | contents of the placed object, or of the pattern | yes |
| generators | type EDB with properties 0x80 to 0x83 | yes |
| monster numbers | table 785BE4 | patch |
| spawning areas | `static/areas.flx` | yes |
| things that grow back | property 0x54 | yes |
| hours | property 0x56 | yes |
| limit of 159 | code | no |

**Open:** whether anything in the shipped scripts switches generators on and off by object flag 0x4000 was not looked up.
