# The Avatar's progression

How the Avatar grows in Ultima IX: Ascension: attributes, skills, hit points, mana, armour, and the dangers of water and falls. Read out of `u9.exe`.

**Most of this was not tried in the running game**; where something was, the text says so. Tags: **[H]** read directly in the code or data at the address given; **[M]** read, but the meaning is inferred; **[L]** a guess. "Record" is the 316 bytes the game keeps for each character; the Avatar's is number 0. How the numbers are used in a fight is in [combat.md](combat.md).

## Contents

1. [The short version](#1-the-short-version)
2. [Attributes, hit points and mana](#2-attributes-hit-points-and-mana)
3. [Weapon skills and trainers](#3-weapon-skills-and-trainers)
4. [Intelligence as protection, and why it gets lost](#4-intelligence-as-protection-and-why-it-gets-lost)
5. [Goodness instead of karma](#5-goodness-instead-of-karma)
6. [Armour](#6-armour)
7. [Recovery and potions](#7-recovery-and-potions)
8. [Breath, water and falls](#8-breath-water-and-falls)
9. [The start character file](#9-the-start-character-file)
10. [Flags](#10-flags)
11. [Open questions](#11-open-questions)

## 1. The short version

* There are **no levels and no experience points**. Killing monsters teaches nothing. [M] (none found in the code)
* The Avatar grows at the **shrines** (attributes, hit points, mana), with **trainers** (weapon skills) and with **equipment**.
* Three attributes and five weapon skills each run from 0 to 3.
* The fortune teller's questions at the start decide the first points.
* There is no karma number. Good and bad deeds change the **maximum mana** by 1.

## 2. Attributes, hit points and mana

| Attribute | Record | What it does |
|---|---|---|
| Strength | +0x28 | +2, +4, +8 melee damage at 1, 2, 3; fist damage; range of bows; 30 hit points per point |
| Dexterity | +0x2C | needed for training: level n of a skill needs dexterity n |
| Intelligence | +0x30 | 10 mana a point; +2, +4, +8 spell damage; some protection (section 4) |

**Raising** an attribute adds to what is there: 30 hit points for strength (`NpcRecord::IncreaseStrength`, 4F40A0), 10 mana for intelligence (`NpcRecord::IncreaseIntelligence`, 4F4120). **Setting** it, as a script can, throws the old maximum away: hit points become 30 × strength and mana 10 × intelligence, with 30 and 10 at zero (`NpcRecord::SetStrength` (4F3EF0), `NpcRecord::SetIntelligence` (4F3F60)). Strength raised from 0 to 1 gives 60 hit points; strength *set* to 1 gives 30. [H]

### The start

The Avatar's record begins with 30 hit points, 10 mana and all attributes 0, on map 14. The gypsy's questions store the favoured virtue as a number in flag 480 (`GypsyConversationProcess::Run`, 6881F0). On the way to Britannia the points are given out (`Trigger_SpecialFunction` (548900), function 20). [H]

| Number | Virtue | Path | Attributes | Hit points | Maximum mana |
|---|---|---|---|---|---|
| 0 | Honesty | mage | intelligence 2 | 30 | 35 |
| 1 | Compassion | bard | dexterity 2 | 30 | 15 |
| 2 | Valor | fighter | strength 2 | 90 | 15 |
| 3 | Justice | druid | intelligence 1, dexterity 1 | 30 | 25 |
| 4 | Sacrifice | tinker | strength 1, dexterity 1 | 60 | 15 |
| 5 | Honor | paladin | strength 1, intelligence 1 | 60 | 25 |
| 6 | Spirituality | ranger | all 1 | 60 | 20 |
| 7 | Humility | shepherd | all 0 | 30 | 25 |

The two number columns are worked out from the steps in the code.

### The shrines

Each of the eight shrines gives +10 maximum hit points, +10 maximum mana, and one point in an attribute of your choice that is still below 3. If all three are at 3, it gives 10 more mana instead. (For example `ShrineCompassionConversationProcess::Run` (6E74D0); the other seven do the same.) [H]

What follows from this, by arithmetic:

* Three attributes at 3 need 9 points. A start with two points reaches that with one shrine to spare, Spirituality with two. **Humility ends one point short**: 0 + 8.
* The maximum hit points are 30 + 90 + 80 = **200**. The full length of the health bar is also 200 (`HealthBar::Draw`, 5D0DD0).

## 3. Weapon skills and trainers

Five skills, each 0 to 3: bare hands (record +0x124), one-handed (+0x128), two-handed (+0x12C), staff (+0x130), bow (+0x134).

A skill does **not** raise damage or the chance to hit. It opens attack modes: level 1 the attack with Alt, level 2 the one with Ctrl, level 3 the one with both keys (`PlayerControl::StartAttack`, 5B12C0). What the modes do is in [combat.md](combat.md#3-weapon-classes-and-attack-modes). [H]

Every trainer asks for dexterity equal to the new level. [H]

| Skill | Level | Trainer | Price | Function |
|---|---|---|---|---|
| Bare hands | 1, 2, 3 | Phineus | 300, 2000, 5000 gold | `PhineusConversationProcess::Run` (6D9150) |
| One-handed | 1 | Keller | 300 gold | `KellerConversationProcess::Run` (6FA570) |
| | 2 | Old Jak | 2000 gold, later 1500 | `OldJakConversationProcess::Run` (6A8D90) |
| | 3 | Lyssa | free | `LyssaConversationProcess::Run` (6816B0) |
| Two-handed | 1 | Duncan | free, for his dagger | `DuncanConversationProcess::Run` (6C5FD0) |
| | 2 | Duncan | 2500 gold | `DuncanConversationProcess::Run` (6C5FD0) |
| | 3 | Hawkwind | free | `HawkwindConversationProcess::Run` (684D40) |
| Staff | 1 | Peg Leg Joe | 250 gold | `PegLegJoeConversationProcess::Run` (6B8620) |
| | 2 | Raphael | 2500 gold | `RaphaelConversationProcess::Run` (6B11A0) |
| | 3 | Bakura | the Britannian Star | `BakuraConversationProcess::Run` (693C00) |
| Bow | 1 | Leon | 300 gold | `LeonConversationProcess::Run` (6F5A30) |
| | 2 | Raliegh | 2000 gold | `RalieghConversationProcess::Run` (69B330) |
| | 3 | Iolo | free, with his bow | `IoloConversationProcess::Run` (6FDD60) |

Phineus must be beaten in a fist fight. Your belongings are locked away for the fight and come back afterwards. If you lose, the gold is gone. [H]

The mage, fighter, paladin and shepherd start with dexterity 0. They cannot learn any skill before a shrine has raised it.

## 4. Intelligence as protection, and why it gets lost

Intelligence should lower damage of some types: to 95, 90 and 80 percent at 1, 2 and 3. The Mage Shield should take off another 10 points. This covers fire, cold, lightning and two types without a known name; not slash, blunt, thrust, arrow or magic. `AI_Avatar::UpdateDamageMultipliers` (418060) [H]

In practice this rarely works, for these reasons: [H]

1. The values are worked out only at the moment intelligence is **raised** (`NpcRecord::IncreaseIntelligence`, 4F4120). Two more places were meant to do it when the Mage Shield is put on or taken off, but their condition can never be true.
2. The values are **not saved**. When a game is loaded, the Avatar's behaviour object is built again with plain values of 1.0 (`AI_Base::AI_Base` (43BFF0), `NpcObjectTable::InitNpc` (4F29D0)), and nothing recalculates them.

So the protection lasts from a shrine until the next loading. The Mage Shield counts only if it is worn at the moment a shrine raises intelligence. As a shield for blocking it works normally.

## 5. Goodness instead of karma

Mana doubles as the measure of virtue. [H]

* **Conversations**: 22 characters can change it by +1 or −1, for example for freeing a prisoner, giving to a beggar, or being cruel (`ConversationProcess::ChangeMaxMana`, 61B070).
* **Map scripts** can change it too, by up to 5 points ([list](quests-and-characters.md)).
* **Attacking innocents**: every hit on one of 164 peaceful characters costs 1 mana and 1 of the maximum mana (`AI_Avatar::OnHitLanded` (417020), `NpcRecord::DecreaseMaxMana` (4F4030)). Guards may come as well: see [combat.md](combat.md#14-calling-for-help).
* **Who judges it**: the fortune teller Irina gives one of three answers: below 20, up to 40, above 40 (`IrinaConversationProcess::Run`, 6CF9F0). She reads the **present** mana, not the largest. So an Avatar who has just cast spells is judged as worse, and a shrine or a mage's start counts as goodness.
* Prices in shops do not depend on it.

A few good deeds can be repeated without limit, for example giving Serpentwyne to Hayley (`HayleyConversationProcess::Run`, 6B99A0).

## 6. Armour

Six places: helmet, gauntlets, leggings, arms, chest, boots. Each piece has a largest defence. For every blow the game rolls from 0 to that number for each piece and adds the results. So the average is **half** the number below. `Avatar_RollArmorDefense` (413CA0), table 0x780C70 [H]

| Set | Level | Helm | Gauntlets | Leggings | Arms | Chest | Boots | Sum |
|---|---|---|---|---|---|---|---|---|
| Leather | 1 | 2 | 1 | 2 | 2 | 5 | 3 | 15 |
| Chain | 2 | 3 | 3 | 4 | 4 | 8 | 3 | 25 |
| Plate | 3 | 6 | 6 | 11 | 8 | 18 | 6 | 55 |
| Bone | 4 | 2 | 4 | 8 | 7 | 15 | 5 | 41 |
| Wyrmguard | 5 | 4 | 4 | 6 | 5 | 5 | 4 | 28 |
| Blackrock | 6 | 9 | 8 | 14 | 10 | 25 | 9 | 75 |
| Magic pieces | 7 | 2 | 3 | 3 | 2 | 5 | 2 | 17 |

Levels 8, 9 and 10 (sums 17, 6 and 7) are left out: they are probably sets of clothes [M]. Blackrock is the best armour by numbers and has no other effect. A shield adds a tenth of its roll, blocking or not.

**The magic pieces** (level 7) protect little but each does something (`Avatar_EquipArmor`, 413A50): [H]

| Piece | Effect |
|---|---|
| Helm of Radiance | gives light |
| Gauntlets of Fury | +5 melee damage |
| Legs of Sentri | higher and longer jumps |
| Arms of the Magi | mana costs a quarter, at least 1 (`SpellManager::SpendMana`, 5F0ED0) |
| Chest of the Troll | 1 hit point every 10 seconds, but because of a fault only at times: each time a piece of armour is put on or off, or a map is loaded, while the chest is worn, the healing changes between on and off (`BreastplateOfRegeneration::Run`, 414220) |
| Swamp Boots | poisonous water does no harm |

The Boots of Levitation (level 11) let the Avatar float, but only on maps 40 and 58. The Kiran Shield gives +5 maximum mana while worn (`NpcRecord::ApplyEquipEffect` (4F42F0), `NpcRecord::RemoveEquipEffect` (4F4910)). [H]

Heavy armour makes the Avatar sink in water (`AvatarMovementCon::Run`, 418B80). Scripts can put on a whole set at once (`Avatar_WearArmorSet`, 5B7220). [H]

## 7. Recovery and potions

Hit points and mana do not come back with time; I found no such code. [M] The list of ways to heal is in [combat.md](combat.md#12-poison-and-healing).

| Potion number | Effect (`DrinkPotionProcess::Run`, 62C5F0) |
|---|---|
| 0 | invisibility |
| 1 | Mana Breath: no breath needed |
| 2 | poison, 10 points |
| 3 | mana to its maximum |
| 4 | invulnerable for 5 seconds |
| 5 | cures poison |
| 6 | light healing |
| 7 | Infernal Armor |
| 8 | restores everything (`DrinkPotionProcess::RestoreEverything`, 62CF70) |
| 9 | serpent venom |

**Serpent venom** gives +10 % damage with weapons and fists for 30 seconds, at most 60 if more is drunk. When it ends it takes 15 % of the present hit points. `SerpVenomEffect::Init` (638840), `SerpVenomEffect::~SerpVenomEffect` (6386F0) [H]

## 8. Breath, water and falls

`AvatarMovementCon::Run` (418B80) handles water every frame. None of this applies on map 14. [H]

* **Breath** is 100 points. Under water it falls by 1 every 300 ms, so it lasts **30 seconds**. At the surface it refills by at most one point per frame: in 2 seconds at 50 frames per second or more, in 3.3 seconds at 30.
* **Without breath** the Avatar loses 1 hit point **every frame**, after a pause of 100 ms. The damage depends on the speed of the computer: 30 hit points a second at 30 frames per second, 60 at 60. (Tried in our clang build on 2026-12-25: 20 frames without breath, the first of them during the pause, cost 17 hit points.)
* **In the deep sea** breath falls faster with depth, and Mana Breath does not help. Without breath the loss is 20 hit points a frame, which kills almost at once.
* **Mana Breath** stops the loss of breath elsewhere.
* **Poisonous water** adds 1 point of poison every 200 ms, except on map 22 or with the Swamp Boots.

**Falls** hurt by the speed at landing: from 0 to 30 hit points, without help from armour. Falling into water is harmless. `AvatarMovementCon::FinishMove` (419460) [H]

## 9. The start character file

The game can start with a ready-made Avatar from a text file, instead of the usual beginning. It is probably a tool left over from development. It is read when the option `Start` in the section `[Game]` of the options file asks for it. `CharacterFile_Load` (554160) [H] for the file, [M] for its purpose.

| Part | Content |
|---|---|
| Version | must be 100 |
| Place and time | map, position, direction, day, time |
| Attributes and skills | limited to 0 to 3 |
| Hit points and mana | present and largest |
| Belongings | backpack, toolbelt, gold, arrows |
| Armour | a level for each of the six places |
| Interface | which parts are shown, such as compass and backpack |
| Flags | 480 story flags by name |

## 10. Flags

A flag is a number the game remembers for the story. Those that matter here:

| Flag | Meaning |
|---|---|
| 480 | favoured virtue, 0 to 7 |
| 18 | Iolo has given his bow and lesson |
| 93 | the demons are slain: Old Jak becomes cheaper |
| 160, 161, 162 | the three victories over Phineus |
| 768 | a fight with Phineus is running |

## 11. Open questions

* Property 0x54, which editors label "Regeneration", has nothing to do with health: it marks things that grow back ([loot-and-spawning.md](loot-and-spawning.md#8-things-that-grow-back)). For property 0x55 no reader was found. [M]
* The two damage types 0x10 and 0x20, which intelligence should also lower, have no certain name.
