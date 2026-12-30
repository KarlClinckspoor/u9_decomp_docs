# Ultima IX: the magic system

How magic works in Ultima IX: Ascension (GOG `u9.exe`, SHA-256 `83915175...`), as the decompilation shows it. Every
statement names the function that implements it, as `Class::Name` followed by its address in hexadecimal. The names are
ours; the original ones are not known. This file holds descriptions, names, addresses, constants and formulas only, no
decompiled code. Most of it was not tried in the running game. See [README.md](README.md) for conventions,
[rituals-and-alchemy.md](rituals-and-alchemy.md) for rituals, reagents and potions, and
[items-and-use.md](items-and-use.md) for item properties.

Confidence tags: **[H]** read directly in code or data at the address given; **[M]** read, but the meaning is an
inference from context; **[L]** a guess. *(unsure)* and *(inference)* mark single statements in the same way.

Contents
1. [Where the data lives](#1-where-the-data-lives)
2. [The spell table](#2-the-spell-table)
3. [The spells, one by one](#3-the-spells-one-by-one)
4. [How a cast works](#4-how-a-cast-works)
5. [Spell classes and their virtual methods](#5-spell-classes-and-their-virtual-methods)
6. [Damage, resistance and multipliers](#6-damage-resistance-and-multipliers)
7. [The Avatar: learning and casting](#7-the-avatar-learning-and-casting)
8. [NPCs and creatures that cast](#8-npcs-and-creatures-that-cast)
9. [Data or code](#9-data-or-code)

---

## 1. Where the data lives

* **The spell table is code.** `SpellManager::BuildSpellTable` (5ECE90), called once at start-up from
  `GameWindow::Init` (49D890), makes 47 calls to `SpellManager::DefineSpell` (5ECC60), one per entry, with the numbers as immediate arguments. No file holds spell
  stats. The entries are stored in the spell manager object (pointer at 0x84F810) as an array of pointers; the
  entry for spell number `n` is at index `n - 1`, so most code reads the entry as "manager base + 4n - 4". **[H]**
* **Names come from `static/misctext.flx`.** `SpellManager::DefineSpell` (5ECC60) replaces the English literal in the table with
  the misctext string at index `n + 0x65` for spells 1-36 (for example record 102 is "E - Stone"), index `n + 0x71` for
  spells 37-45 (the rituals, records 150-158) and record 102 again for spell 47. The prefix letter is the element:
  E earth, A air, F fire, W water (spell number mod 4 = 1, 2, 3, 0; see section 4, *Element blocks*). **[H]** for the
  indices, **[M]** for the element reading of the letters.
* **Mantras ("words") are literals in the exe**, copied into the entry. The ritual entries hold the placeholder
  "Foo"; the rituals do not use it.
* **Items** that cast: scrolls are item types 5330-5371 (0x14D2-0x14FB, names "Scroll: ..." in `TYPENAME.FLX`),
  mapped to spell numbers by `SpellManager::GetSpellOfScrollType` (5F0220). The eight reagents are item types 2192-2199 (0x890-0x897): Black pearl,
  Blood moss, Garlic, Ginseng, Mandrake root, Nightshade, Silk, Sulphurous Ash. Property 0x14 ("Enchantment") on an item
  holds a spell number in its high 16 bits (`ObjectHandle::GetEnchantSpell` (4C57A0)). **[H]**
* **Creatures that cast** read two properties of their placed object, 0x72 and 0x73 (64-bit mask, bit n = spell n), and
  the caster's mana from `runtime/NPC.FLX` (record +0x3A current, +0x3C max). **[H]**
* **The Avatar's known spells** are a 64-bit mask inside the Avatar's NPC record (+0x118, bit n = spell n), which is
  saved with the game. `NpcRecord::LearnSpell` (4F3740) sets a bit, `NpcRecord::ForgetSpell` (4F3780) clears one,
  `NpcRecord::KnowsSpell` (4F3700) tests one. **[H]**

---

## 2. The spell table

### Entry layout

`SpellManager::DefineSpell` (5ECC60) allocates 0x24 bytes per entry. **[H]**

| offset | size | meaning |
|---|---|---|
| +0x00 | u32 | spell number (1-47; 46 is the failure marker) |
| +0x04 | u32 | category: 0 offensive, 1 control/summon, 2 healing, 3 movement, 5 utility. Used by the NPC spell chooser (section 8). **[M]** |
| +0x08 | u32 | targeting flags (see below) |
| +0x0C | u32 | damage-type bits (the same bits as the combat multiplier columns: 0x1 slash, 0x2 blunt, 0x20 earth?, 0x40 fire, 0x80 cold, 0x100 magic, 0x400 lightning; 0x10 unknown) |
| +0x10 | u8 | minimum damage |
| +0x11 | u8 | maximum damage |
| +0x14 | f32 | mana drained **per second** while a sustained spell is active (0 = not drained) |
| +0x18 | u8 | mana cost of one cast |
| +0x19 | u8 | the reagents for binding the spell, one bit each: 0x01 Sulphurous Ash, 0x02 Ginseng, 0x04 Garlic, 0x08 Blood Moss, 0x10 Silk, 0x20 Black Pearl, 0x40 Nightshade, 0x80 Mandrake Root. The recipes are in [rituals-and-alchemy.md](rituals-and-alchemy.md#the-recipes) |
| +0x1A | u8 | 1 = sustained (timed) spell, a cast toggles it off again |
| +0x1C | char* | mantra (words) |
| +0x20 | char* | display name |

**Targeting flags** *(inference from how `AI_Avatar::Update` (417150) and `AI_Mage::CastSpell` (4DD490) test
them)*: value 2 = no target, cast on self or around the caster; bit 2 (4) = a point on the
ground (the game creates a marker object of type 0x6F6 there); bit 3 (8) = an object or item; bit 4 (0x10) = a
creature; 0x80000000 = extra flag on Gust and Fireball (probably "projectile" or "uses a line of fire").

**The damage min and max are used only by spells that call `Spell::RollDamage` (5F1E40).** Spells with 0-0 deal no
damage this way. The roll is `random(min, max)` plus `1 << Int` when the caster's Int (NPC record +0x30) is 1-3
(`SpellManager::RollDamage` (5F0B70)). **[H]**

### The table

Spell numbers, mantras, categories and costs are from `SpellManager::BuildSpellTable` (5ECE90) **[H]**. "Circle" is from
`SpellManager::GetSpellCircle` (5F0C20) (spell number -> circle; spells that fall to the default, 1-4, are circle 0) **[H]**; the spellbook
pages and strings "First Circle ... Eighth Circle", "Linear Spells" fit (circle 0 = Linear). "Sust." = mana per second
while active. Targeting is shown as the raw value.

| # | Name (misctext) | Mantra | Circle | Cat | Target | Dmg type | Dmg | Mana | Sust. | Class and `Run` method |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | E - Stone | In Bet Ylem | 0 | 0 | 4 | 0x2 | 1-3 | 0 | - | `SpellStone::Run` (643550) |
| 2 | A - Gust | In Hur | 0 | 5 | 0x80000004 | - | - | 0 | - | `SpellGust::Run` (644680) |
| 3 | F - Ignite | In Flam | 0 | 5 | 8 | - | - | 0 | - | `SpellIgnite::Run` (644C60) |
| 4 | W - Douse | An Flam | 0 | 5 | 0xC | - | - | 0 | - | `SpellDouse::Run` (6453A0) |
| 5 | E - Create Reagents | In Ort Ylem | 1 | 5 | 2 | - | - | 5 | - | `SpellCreateReagents::Run` (650BD0) |
| 6 | A - Telekinesis | Ort Por Ylem | 3 | 5 | 8 | - | - | 15 | - | `SpellTelekinesis::Run` (651180) |
| 7 | F - Light | In Lor | 1 | 5 | 2 | - | - | 5 | 0.0167 | `SpellLight::Run` (651A20) |
| 8 | W - Light Heal | Mani | 1 | 2 | 2 | - | - | 5 | - | `SpellLightHeal::Run` (6522E0) |
| 9 | E - Crystal Barrier | In Vas Ylem | 2 | 1 | 4 | - | - | 10 | - | `SpellCrystalBarrier::Run` (640B10) |
| 10 | A - Lightning Bolt | Ort Grav | 1 | 0 | 0x14 | 0x410 | 22-25 | 5 | - | `SpellLightningBolt::Run` (641180) |
| 11 | F - Infernal Armor | Uus Flam Sanct | 2 | 5 | 2 | 0x40 | 5-10 | 10 | 0.5 | `SpellInfernalArmor::Run` (642530) |
| 12 | W - Cure | An Nox | 2 | 2 | 2 | - | - | 10 | - | `SpellCure::Run` (642D30) |
| 13 | E - Meteorite | Kal Jux Ylem | 6 | 0 | 4 | 0x20 | 50-55 | 30 | - | `SpellMeteorite::Run` (64E4F0) |
| 14 | A - Wizard Eye | Por Ort Wis | 4 | 5 | 2 | - | - | 20 | 0.5 | `SpellWizardEye::Run` (64EF50) |
| 15 | F - Fireball | Vas Flam Hur | 3 | 0 | 0x80000014 | 0x40 | 30-35 | 15 | - | `SpellFireball::Run` (64F840) |
| 16 | W - Fog | An Wis Hur | 3 | 5 | 2 | - | - | 15 | 0.25 | `SpellFog::Run` (64FE90) |
| 17 | E - Charm | An Xen Ex | 3 | 0 | 0x10 | - | - | 15 | 0.25 | `SpellCharm::Run` (64C990) |
| 18 | A - Ethereal Sight | In Quas Wis | 2 | 5 | 2 | - | - | 10 | 0.05 | `SpellEtherealSight::Run` (64CFC0) |
| 19 | F - Day | Vas Lor | 4 | 5 | 2 | - | - | 20 | 0.0167 | `SpellDay::Run` (64D860) |
| 20 | W - Freeze | Vas An Flam Grav | 4 | 1 | 0x18 | 0x80 | 0-0 | 20 | - | `SpellFreeze::Run` (64DD60) |
| 21 | E - Summon Undead | Kal Corp Xen | 5 | 1 | 0xC | - | - | 25 | - | `SpellSummonUndead::Run` (64ABF0) |
| 22 | A - Levitate | Por Uus Ylem | 5 | 3 | 2 | - | - | 25 | - | `SpellLevitate::Run` (64B3C0) |
| 23 | F - Bolt of Flame | Vas Flam Por | 5 | 0 | 4 | 0x40 | 10-15 | 25 | 1.5 (not flagged sustained) | `SpellFlameThrower::Run` (64B6E0) |
| 24 | W - Full Heal | Vas Mani | 5 | 2 | 2 | - | - | 25 | - | `SpellFullHeal::Run` (64BEB0) |
| 25 | E - Death | Kal An Lor Corp | 7 | 0 | 0x10 | 0x20 | 100-100 | 35 | - | `SpellDeath::Run` (63E130) |
| 26 | A - Invisibility | Sanct Lor | 6 | 5 | 2 | - | - | 30 | 1.0 | `SpellInvis::Run` (63EB10) |
| 27 | F - Ring of Fire | Kal Por Flam Grav | 6 | 0 | 2 | 0x40 | 20-35 | 30 | - | `SpellRingOfFire::Run` (63FB00) |
| 28 | W - Mana Breath | Ort Mani Hur | 6 | 5 | 2 | - | - | 30 | 2.5 | `SpellManaBreath::Run` (63FF50) |
| 29 | E - Time Stop | An Tym | 4 | 5 | 2 | - | - | 20 | 20.0 | `SpellTimeStop::Run` (648C40) |
| 30 | A - Teleport | Ort Por | 7 | 3 | 4 | - | - | 35 | - | `SpellTeleport::Run` (649350) |
| 31 | F - Summon Daemon | Kal Vas Corp Xen | 7 | 5 | 4 | - | - | 35 | - | `SpellSummonDeamon::Run` (649DC0) |
| 32 | W - Frost Storm | Vas An Flam Hur | 7 | 0 | 2 | 0x80 | 5-40 | 35 | - | `SpellFrostStorm::Run` (64A390) |
| 33 | E - Earthquake | Vas Por Ylem | 8 | 0 | 2 | 0 | 30-50 | 40 | - | `SpellEarthquake::Run` (646440) |
| 34 | A - Lightning Storm | Vas Grav Hur | 8 | 0 | 4 | 0x410 | 40-45 | 40 | - | `SpellLightningStorm::Run` (646E60) |
| 35 | F - Inferno | Vas Kal Flam Grav | 8 | 0 | 2 | 0x40 | 35-40 | 40 | - | `SpellInferno::Run` (6476B0) |
| 36 | W - Searing Rain | Vas Kal An Flam Jux | 8 | 0 | 2 | 0x80 | 10-85 | 40 | 2.5 | `SpellAcidRain::Run` (648070) |
| 37 | Sanctify (ritual) | Foo | - | 5 | 4 | - | - | 0 | - | no class |
| 38 | Bind (ritual) | Foo | - | 5 | 8 | - | - | 0 | - | `BindRitual::Run` (65E4E0) |
| 39 | Restoration (ritual) | Foo | - | 5 | 2 | - | - | 0 | - | no class |
| 40 | Return (ritual) | Foo | - | 5 | 4 | - | - | 0 | - | no class |
| 41 | Spirit Speak (ritual) | Foo | - | 5 | 2 | - | - | 0 | - | no class |
| 42 | Reunite Body and Spirit (ritual) | Foo | - | 0 | 2 | - | - | 0 | - | no class |
| 43 | Summon Pyros (ritual) | Foo | - | 5 | 2 | - | - | 0 | - | no class |
| 44 | Barrier of Life (ritual) | Foo | - | 5 | 8 | - | - | 0 | - | no class |
| 45 | Armageddon (ritual) | Foo | - | 5 | 2 | - | - | 0 | - | `SpellArmageddon::Run` (645FE0) |
| 46 | SpellFailure | Foo | - | 5 | 2 | - | - | 0 | - | `SpellFailure::Run` (6486F0) |
| 47 | E - Stone (second entry) | In Bet Ylem | - | 0 | 8 | 0x2 | 10-20 | 10 | - | `SpellBigStone::Run` (645950) |

Notes on the table. **[H]** unless marked.

* Display names differ from the exe literals in three places: entry 23 is "Bolt of Flame" in misctext (literal "Flame
  Thrower"), entry 36 "Searing Rain" (literal "Acid Rain"), entries 39-45 take the ritual names (literals such as
  "Mana Recover", "Moongate", "Berserker", "Resurrect" are leftovers of an earlier design). The class names follow
  the literals.
* The entries of the rituals are added in the order 39, 41, 42, 40, 44, 43, 45, while the code finds an entry by its
  number. So a look-up of 40 gives the entry of Spirit Speak, 41 that of 42, 42 that of 40, and 43 and 44 are exchanged.
  As rituals have no cost and no damage, this has almost no effect.
* The numbering is by element and tier: spells 1-36 are four elements (E, A, F, W) by nine tiers in steps of four, but
  the **circle** (`SpellManager::GetSpellCircle` (5F0C20)) does not follow the tier; for example Lightning Bolt (10) is circle 1 and Telekinesis
  (6) circle 3. The circles are:

  | circle | spells |
  |---|---|
  | 0 | 1 Stone, 2 Gust, 3 Ignite, 4 Douse |
  | 1 | 5 Create Reagents, 7 Light, 8 Light Heal, 10 Lightning Bolt |
  | 2 | 9 Crystal Barrier, 11 Infernal Armor, 12 Cure, 18 Ethereal Sight |
  | 3 | 6 Telekinesis, 15 Fireball, 16 Fog, 17 Charm |
  | 4 | 14 Wizard Eye, 19 Day, 20 Freeze, 29 Time Stop |
  | 5 | 21 Summon Undead, 22 Levitate, 23 Bolt of Flame, 24 Full Heal |
  | 6 | 13 Meteorite, 26 Invisibility, 27 Ring of Fire, 28 Mana Breath |
  | 7 | 25 Death, 30 Teleport, 31 Summon Daemon, 32 Frost Storm |
  | 8 | 33 Earthquake, 34 Lightning Storm, 35 Inferno, 36 Searing Rain |

* Spells 37-45 are the nine **rituals** (misctext 150-158); their table entries carry no costs or damage. Only 38 (Bind)
  and 45 (Armageddon) have classes; the others are done by conversations and by objects in the world, see
  [rituals-and-alchemy.md](rituals-and-alchemy.md).
* Entry 47 is a second "Stone" (a larger version thrown by Zhah, section 8). It is not in any circle.
* **Costs are mostly 0 for circle 0 and 5-40 above it**: the cost grows with the entry's position in the table, not with
  the circle (Lightning Bolt, circle 1, costs 5; Death, circle 7, 35; Earthquake 40).
* The mana pool is the caster's NPC record (+0x3A current, +0x3C max). The Avatar's record in `NPC.FLX` starts with 10
  (current, max and base all 10); the shipped Generic Mage has 128, the Liche 500, the Slasher Demon 150. **[H]**
* Spell 22 Levitate, 29 Time Stop and the weather spells are described in section 3.

---

## 3. The spells, one by one

Every spell class is a process, that is an object whose `Run` method the game calls once per frame (section 5). Times
are in milliseconds. "From an item" means cast from a scroll or a potion, by a weapon with a spell, or by some trigger
scripts: no mana is paid, and a sustained spell then has a fixed time limit instead of a mana drain. A spell on the
toolbelt (class 0x1593) is **not** such a cast: it costs mana like one from the book. Shape checks such as "needs open
sky" are made before the mana is paid; if they fail the spell fizzles. **[H]** for this section unless marked.

**Skeleton.** In phase 0 `Run` starts the cast animation (`Spell::PlayCastAnimation` (5F3250); Stone, Light Heal,
Lightning Bolt, Infernal Armor, Cure, Fireball and Invisibility skip it for item casts) and makes the visual effect
(`Effect_SpawnSpellObjectToObject` (5F59D0) or `Effect_SpawnSpellOnObject` (5F5490)). In phase 1 it waits until the
effect object is gone, applies its result and ends itself.

**Intelligence.** Where the text says "roll", it is the table damage plus a bonus of 2, 4 or 8 points for Intelligence
1, 2 or 3 (section 6).

### Circle 0 (linear spells, free of mana)

* **1 Stone** (`SpellStone::Run` (643550)). A thrown stone. Blunt damage in a radius of 64 around the impact. The amount
  is random 1-3 plus the plain Intelligence value (0-3), not the usual bonus.
* **2 Gust** (`SpellGust::Run` (644680), `BlowItems::Run` (643C80)). Pushes loose things within 128 units of a point 64
  ahead of the wind effect, with a strength of at most 500 that falls off with distance and to the sides. Only types
  with a weight byte of 1 to 254 move. Fixed hanging things (class 0x24D, such as signs) start to swing instead. Within
  1280 units a marker object with link number 0xEF32 (at most 100 units higher or lower) gets its trigger script run: a
  puzzle hook for map makers. As long as the Avatar is that near to such a marker, nothing is pushed.
* **3 Ignite** (`SpellIgnite::Run` (644C60)). Sends a fire event to the target. Accepts only torches and other lights
  (class 0x240), the binding ritual circle (0x14C6) and cobwebs (0xBB4) (`SpellIgnite::CanCastOn` (644A80)).
* **4 Douse** (`SpellDouse::Run` (6453A0)). Sends a cold event with damage 0. Aimed at the ground it reaches 32 units.
  The check `SpellDouse::CanCastOn` (645160) wants a light (class 0x240) or a fire (0xEAD); near a point on the ground only
  a fire counts.

### Circle 1

* **5 Create Reagents** (`SpellCreateReagents::Run` (650BD0)). Makes **one** reagent, not a set. Which one depends on
  the ground under the caster; the table is in [rituals-and-alchemy.md](rituals-and-alchemy.md#create-reagents). It
  appears at one of up to ten places 16 to 64 units from the edge of the caster's body (16 directions, 4 distances)
  where the surface below is the open ground itself (within 10 units of the height of the terrain). Without such a
  place, for example indoors or on a bridge, the spell is refused (`SpellCreateReagents::CanCast` (650440)).
* **7 Light** (`SpellLight::Run` (651A20)). A light that floats after the caster. The table drain is one point a minute.
  From an item it lasts 300,000 ms (5 minutes). It cannot be cast with the feet below the water surface
  (`SpellLight::CanCast` (651870)). A second Light takes over the lamp of the first.
* **8 Light Heal** (`SpellLightHeal::Run` (6522E0)). The caster gets 30 health at the moment the effect **starts**.
* **10 Lightning Bolt** (`SpellLightningBolt::Run` (641180)). A creature as target is hit directly, with type 0x410 and
  **without resistance or defence** (section 6): the full roll always arrives. If the target is a thing, the bolt does area
  damage within 75 units instead, which is resisted in the normal way.

### Circle 2

* **9 Crystal Barrier** (`SpellCrystalBarrier::Run` (640B10)). A solid crystal wall (type 0x130F). It is refused within
  160 units of another barrier. A creature within 80 units plus its body radius blocks it only if its feet are 0 to 80
  units **above** the aimed point; at the same height or lower it does not (`SpellCrystalBarrier::CanCastAt` (640690)).
  The search covers 80 units around the point, and only the first barrier or creature that it finds is tested, so a
  second one can slip through. It lasts about 30 s (450 steps of 66 ms) from the spellbook, the toolbelt or a scroll. If
  a trigger script casts it as an item, it stays for good (999,999,999 steps).
* **11 Infernal Armor** (`SpellInfernalArmor::Run` (642530)). A fire aura, 0.5 mana a second, 45,000 ms from an item. Every
  5000 ms it does **1 point** of fire damage to creatures within 128 units and to things within 32. Defence is
  subtracted, so against almost everything the result is 0. The table damage 5-10 is never used.
* **12 Cure** (`SpellCure::Run` (642D30)). Ends poison and charm **of the caster**, not of a target.
* **18 Ethereal Sight** (`SpellEtherealSight::Run` (64CFC0)). Shows hidden things within 1024 units: objects with flag
  0x1000 and property 0x20 = 0xFF. Things with a link number are left out, so secrets that belong to a script stay
  hidden. 45,000 ms from an item.

### Circle 3

* **6 Telekinesis** (`SpellTelekinesis::Run` (651180)). Uses a thing at a distance, as if the caster stood beside it. It
  has no check of its own.
* **15 Fireball** (`SpellFireball::Run` (64F840)). At the impact: the roll as fire damage within 70 units, a blunt event of
  damage 0 within 200 (it breaks crates and barrels), and a push for loose things within 150 of up to 200 sideways and 300 up.
* **16 Fog** (`SpellFog::Run` (64FE90)). Brings the storm cloud of the weather system to the player within 5 s, without
  rain or lightning, and makes **all creatures leave combat** (`NpcManager::MakeAllLeaveCombat` (4F9AE0)). They cannot start a
  fight again until the spell ends (`NpcManager::AllowCombatForAll` (4F9B00)). It drains mana even when it comes from an item. Only
  running out of mana, a second cast or another weather spell ends it.
* **17 Charm** (`SpellCharm::Run` (64C990)). The target fights for the caster (`NpcManager::CharmNpc` (4F99E0)). 15,000 ms
  from an item. The Avatar cannot charm the Guardian (NPC 0xA0) (`SpellCharm::CanCastOn` (64C7A0)). The spell ends when the
  target dies or is unloaded; then the former friend turns on the charmer again (`NpcManager::EndCharm` (4F9A50)).

### Circle 4

* **14 Wizard Eye** (`SpellWizardEye::Run` (64EF50)). The view goes to a flying, invisible eye (NPC 0xEA) that the player
  steers. The caster is **not** hidden; the body only stops being solid while the spell runs. 30,000 ms from an item.
  Story flag 0x2F0 forbids it (`SpellWizardEye::CanCast` (64EE50)).
* **19 Day** (`SpellDay::Run` (64D860)). Daylight while it lasts; 120,000 ms from an item.
* **20 Freeze** (`SpellFreeze::Run` (64DD60)). The target's AI stands still while the ice effect lasts
  (`NpcManager::FreezeNpc` (4F9800)). When it ends, cold damage follows. The table says 0, so only a caster with
  Intelligence does any (2, 4 or 8 points), and it is not resisted.
* **29 Time Stop** (`SpellTimeStop::Run` (648C40)). Every process that is not marked for stopped time stands still. 20
  mana a second, or 10,000 ms from an item. Saving is forbidden, and the Avatar can cast nothing else.

### Circle 5

* **21 Summon Undead** (`SpellSummonUndead::Run` (64ABF0)). A Skeleton (0xCB) or a Zombie (0xCE) at random; creature
  casters can name another type. It is charmed for free but as if from an item: after **15 s** the charm ends and the undead
  attacks its summoner.
* **22 Levitate** (`SpellLevitate::Run` (64B3C0)). A disc (0x1409) lifts the caster by 32 units a second, up to
  2048 units or to just below a ceiling (`LevitationSupport::FindCeiling` (62B950)). When it ends the caster falls. Story flag
  0x2F0 forbids it (`SpellLevitate::CanCast` (64B0A0)).
* **23 Bolt of Flame** (`SpellFlameThrower::Run` (64B6E0)). A stream of fire for at most 3000 ms, which does damage
  within 50 units. The drain of 1.5 a second in the table is never charged. A new roll (10-15) is made at each step of
  the stream, so the total damage depends on the frame rate.
* **24 Full Heal** (`SpellFullHeal::Run` (64BEB0)). All health for the caster, given when the effect of 2250 ms is over.


### Circle 6

* **13 Meteorite** (`SpellMeteorite::Run` (64E4F0)). Needs 1500 units of free sky straight above the target
  (`SpellMeteorite::CanCastAt` (64E2B0)). The meteor comes from a random direction within 22.5 degrees of the vertical;
  up to eight are tried for a clear way, and if none is clear the last one is used. The roll as fire-and-blunt damage
  (0x42, not the 0x20 of the table) within 128 units.
* **26 Invisibility** (`SpellInvis::Run` (63EB10)). Sets flag 0x200 in the caster's NPC record, overwriting the other flags of
  that field. 45,000 ms from an item or the black potion.
* **27 Ring of Fire** (`SpellRingOfFire::Run` (63FB00), `FireRingWatcher::Run` (63F320)). A growing ring. Up to 32
  enemies are remembered at the start; each is hit once when the ring (64 units times the size of the effect, from 45
  below to 83 above its center) reaches it, without resistance. Up to 64 lights within 512 units are lit on the way.
  Because of a fault each light that is lit makes the list of enemies one shorter, so some are not burned (UR-036 in the
  [code review](../CODE_REVIEW.md#53-medium)).
* **28 Mana Breath** (`SpellManaBreath::Run` (63FF50)). Breath under water. Time and mana count only while the Avatar's
  movement state is 3, which is most likely diving **[M]**. On land it pauses instead of running out. 60,000 ms from an
  item. It does not help in the deep sea of map 9.

### Circle 7

* **25 Death** (`SpellDeath::Run` (63E130), `SpellDeath::CanCastOn` (63DFA0)). Refused if the target is invulnerable,
  has a base maximum health of 100 or more, or is of creature class 0x82. From 2500 to 4000 ms after the start the
  target is hurt in every frame with magic damage, meant to add up to its health (or to 100, see
  [UR-013](../CODE_REVIEW.md#ur-013)). If its multiplier against magic is high enough for that to kill it (normally at
  least 1), it also shrinks, and at 4000 ms a last blow of health + 255 finishes it. If not, a fast computer spoils the
  spell: the share of each frame is cut to a whole number, so at 60 frames a second a target with less than about 90
  health loses nothing. **The caster is hurt too**: up to 75 % of the caster's maximum health over the same 1.5 s. The
  share of each frame is cut to a whole number, so a fast computer makes the spell cheap: at 60 frames a second a caster
  with less than about 120 maximum health loses nothing. *(computed from the formula)*
* **30 Teleport** (`SpellTeleport::Run` (649350)). An invisible marker (0x168F) is put at the aimed point for a moment. A map
  script that sees it can set story flag 0x2F1, and then the spell fails. Otherwise the Avatar looks for a place where the body
  fits, going back by half a body width at a time, and arrives turned by 180 degrees. Story flag 0x2F0 forbids the
  spell (`SpellTeleport::CanCast` (649020)).
* **31 Summon Daemon** (`SpellSummonDeamon::Run` (649DC0)). A Demon (0xB8) appears, and then a **normal Charm** is cast
  on it: 15 more mana and 0.25 a second. The Avatar needs 50 mana in all. With less, the demon is hostile.
* **32 Frost Storm** (`SpellFrostStorm::Run` (64A390)). Hail falls for about 20 s **[M]** in a square of 300 units to
  each side, near the place where the caster stood. Each hailstone that lands does the roll as **blunt** damage (type 2,
  not the 0x80 of the table) within 50 units. All stones of one storm use the same roll. It fails if a Frost Storm
  already runs.

### Circle 8

* **33 Earthquake** (`SpellEarthquake::Run` (646440)). 20,000 ms. Every 1000-3999 ms one random creature from a list of up to 32
  enemies takes the roll as blunt damage; the view shakes.
* **34 Lightning Storm** (`SpellLightningStorm::Run` (646E60)). First strike after 1000-1999 ms, then every 1000-4999
  ms. It aims at one of the three creatures nearest to the storm within 512 units; radius 50. The bolts at random places
  within 384 units are only for show. Cast from an item it can also aim at the Avatar. If the Avatar is the caster this
  does the Avatar no harm, because area damage spares the caster, but it hits those who stand near.
* **35 Inferno** (`SpellInferno::Run` (6476B0)). A ring of fire, then four fireballs at random enemies, one every
  1000-2999 ms, with a random 30-45 as strength within 50 units, then a second ring. Without enemies all waves pass at
  once.
* **36 Searing Rain** (`SpellAcidRain::Run` (648070)). Moves the storm of the world to the caster and makes a list of up to 32
  enemies, once. Every 4000 ms one of them takes the roll as **cold** damage. Creatures that come later are safe. 2.5
  mana a second, or 30,000 ms from an item.

### Rituals and spell 47

* **37-45, the rituals**: see [rituals-and-alchemy.md](rituals-and-alchemy.md). Only Bind (`BindRitual::Run` (65E4E0)) and
  Armageddon have classes of their own. **Armageddon** (`SpellArmageddon::Run` (645FE0)) hurts nobody. It plays the end movie:
  number 7 if story flag 302 (the barrier of life is ready) is set, else number 6.
* **47, the big stone** (`SpellBigStone::Run` (645950)): the roll of 10-20 as blunt damage within 70 units. Zhah throws it.

---

## 4. How a cast works

Entry point: `SpellManager::CastSpell` (5ED950). It gets the caster, the spell number, the target, a **flag word**, an
animation number (-1 = pick by spell) and one more value. Flag word: bit 0 = cast from an item (no mana; for some spells
no animation), bit 1 = used with a number key (the thing under the mouse becomes the target at once), bit 2 = the
creature already plays its own animation, bit 3 = a Crystal Barrier from a scroll; the high 16 bits are a parameter, for
example the creature type for Summon Undead. It returns the new spell, or nothing.

It is called by `AI_Avatar::Update` (417150), by the creature AIs of section 8, by `KeyCommand_CastSpell` (5F34F0), by trigger
scripts (`Trigger_SendToObject` (5510A0)), by five potions (`DrinkPotionProcess::ApplyEffect` (62CA20)), by
`NpcManager::ApplyMeleeDamage` (4F79D0) for weapons with a spell, and by the two summoning spells. **[H]**

The steps, in order **[H]**:

1. **Only for the Avatar.** While Time Stop runs, every other spell is ignored without a sound. Story flags 0x16D, 0x16E,
   0x16F and 0x170 block earth, air, fire and water, 0x171 blocks everything (names in the program:
   `EARTH_MAGIC_NEGATED` and so on); a blocked spell fizzles.
2. **Missing target.** If Charm or Death has no target, it takes the creature that the Avatar has locked on to
   (`NpcManager::GetLockedTarget` (4F8FD0)).
3. **Weather.** Fog, Searing Rain and Frost Storm end each other. A second Frost Storm fizzles.
4. **Only one at a time.** Levitate, Earthquake, Lightning Storm and Inferno fizzle while the same spell runs.
5. **Target.** The target is compared with the targeting flags of the table. Without a fitting target the spell fizzles.
6. **Switching off.** A sustained spell that the caster already has running is ended by the second cast (not if either of
   the two came from an item). For Charm the target decides, not the caster; so Charm can be switched off only by casting it
   at the charmed creature.
7. **The check** of the spell itself, `SpellManager::CanCastSpell` (5EF880). Spells 3, 4, 5, 7, 9, 13, 14, 17, 21, 22,
   25, 30 and 31 have one; that of Summon Undead always says yes.
8. **Mana or item.** Normal cast: `SpellManager::HasManaForSpell` (5ED7E0) compares the cost with the caster's mana, and
   `SpellManager::SpendMana` (5F0ED0) takes it. Item cast: a scroll (class 0x1592) whose spell matches is deleted.
9. **The spell object** is made and put into the manager's list (`SpellManager::AddSpell` (5F0FD0)). If the same
   sustained spell exists already, the second one sleeps until the first ends; one from an item goes first.

Every failure makes a `SpellFailure` (`SpellFailure::Run` (6486F0)), which plays the fizzle sound.

**Sustained spells and mana.** `Spell::DrainMana` (5F2760) multiplies the time with the drain rate and takes points as
soon as more than one has come together. At 0 mana the spell ends.

**Arms of the Magi** (arm armor of level 7, type 0x152C). They cut the cost of a cast to a quarter, but never below 1.
The code also quarters the drain of a sustained spell, but with little effect: only the first point takes four times as
long. After each point the counter is set back by the time one point costs at the **full** rate, so the drain then runs
at the full rate. **[H]**, read in the machine code.

**Map changes.** Six sustained spells survive one: Light, Infernal Armor, Ethereal Sight, Day, Invisibility and Mana
Breath. They are saved, ended and made again (`SpellManager::SaveAvatarSpellsForMapChange` (5F1760),
`SpellManager::RestoreAvatarSpells` (5F1950)).

**Cast animation** (`Spell::PlayCastAnimation` (5F3250)), by spell number: 0x3C4 for 1, 15, 17, 23, 47; 0x3DA for 2; 0x3DB for 3,
4; 0x1A6 for 5, 7, 8, 11, 12, 14, 16, 18, 19, 22, 26, 29, 30, 40; 0x365 for 6; 0x3C3 for 9, 20; 0x1A8 for 10; 0x3BA for 13, 27,
34, 36, 46; 0x366 for 21, 25, 32, 45; 0x1A7 for 24; 0x1A9 for 31, 43; 0x367 for 33; 0x45A for 35; none for 28, 37, 38, 39,
41, 42, 44. **[H]**

**Effects.** The pictures of the spells come from `Effect_BuildSpell` (5F5CB0) by spell number and step; everything else comes
from the general effect builder at 60CBE0.

---

## 5. Spell classes and their virtual methods

All spells derive from `Spell` (vtable 0x754800, 25 slots), which is a process. A second constructor of each class
serves for loading a saved game. After a map change `SpellManager::CreateSpellForRestore` (5F1A50) uses it for the six
spells that survive. **[H]**

| slot | method | what it does |
|---|---|---|
| 0x04 | `Run`, per class | one step per frame; the whole logic of the spell |
| 0x08 | `Spell::Save` (5F23B0) | writes the spell to the saved game (version 4) |
| 0x0C | `Spell::Load` (5F2510) | reads it; any other version is refused |
| 0x14 | `Spell::Terminate` (5F22C0) | releases the effect, deletes a left-over target marker (0x6F6), tells the caster, leaves the manager's list |
| 0x2C | `ProcessBase::Finish` (5DDBD0) | called by every `Run` to end the spell |
| 0x54 | `Spell::OnCastAnimEvent` (5F1E20) | the moment in the cast animation when the spell leaves the hand |
| 0x58 | `Spell::OnCastAnimEnd` (5F1E30) | the end of the cast animation |
| 0x5C | `Spell::SaveForMapChange` (5F1E70) | the six spells that survive a map change |
| 0x60 | `Spell::RestoreAfterMapChange` (5F1F60) | restores them after the map change |

**Fields** (offsets in the object): +0x18 process number (0x6A + spell number for 1-36, except Bolt of Flame, which has
0 and so is not saved; Armageddon 0x97, big stone 0xA9); +0xD8 flag word; +0xDC spell number; +0xE0 animation; +0xE4
phase; +0xE8 step; +0xEC elapsed ms; +0xF0 caster; +0xF4 target; +0xF8 effect object; +0xFC parameter; +0x100 and +0x104
a callback; from +0x110 the fields of each spell. **[H]** for the layout, **[M]** for the names.

**The callback.** +0x100 is an index into a general table
of 37 process callbacks (0x78F640), which missiles, ships and doors use as well; +0x104 is the function. Spells use entry
0x10. It tells the AI of the caster, once, that the spell has done its work (`Spell::NotifyCaster` (5F2710)). If the spell ends before
that, `Spell::Terminate` (5F22C0) makes the call.

**Helper classes:** `FireRingWatcher` (rings of fire), `FadeArmorProcess` (the look of Infernal Armor), `BlowItems` (Gust),
`StaticFlameThrower` (the stream of Bolt of Flame and flame traps, `StaticFlameThrower::Run` (64BA30)), `LevitationSupport` (the
disc). The "Magic Dart" (`AI_MagicDart`) is a creature with a natural attack, not a spell.

---

## 6. Damage, resistance and multipliers

* **The roll** (`SpellManager::RollDamage` (5F0B70)): random from minimum to maximum, plus 2, 4 or 8 for Intelligence 1, 2 or 3.
  All NPC records have Intelligence 0. **[H]** The random function gives maximum + 1 once in 32,768 rolls.
* **Area route.** `Damage_Area` (623050) collects up to 4096 objects within the radius. Creatures and things are chosen by
  a mask (2 = creatures, 1 = things); the attacker is spared by comparing type numbers. Each creature gets
  `NpcRecord::TakeEnvironmentDamage` (4F3660) with flags 6, each thing the usecode damage event, at most 255. **[H]**
* **Direct route.** The spell calls the same function for one creature with its own flags. **[H]**
* **What the flags do** (`NpcManager::ApplyEnvironmentDamage` (4F89E0)): value 4 turns on **both** the creature's multiplier for
  the damage type (`CombatMult::ApplyMultiplier` (449F10)) and the subtraction of defence (random 0 to the defence value; for
  the Avatar armor and shield). Value 1 scatters the place of the hit. An invulnerable creature takes nothing. The result is never below
  0. **[H]**

| Resisted (flag 4) | Never resisted (flags 0) |
|---|---|
| Stone, Big Stone, Fireball, Meteorite, Infernal Armor, Lightning Bolt on a thing (area), Frost Storm (type 2), Lightning Storm, Bolt of Flame (0x40) and the fireballs of Inferno (0x40): by area. Earthquake (type 2) and Searing Rain (type 0x80): directly | Lightning Bolt on a creature (0x410), Ring of Fire and the two rings of Inferno (0x40), Freeze (0x80), Death (0x100) |

So a creature that is immune to fire takes nothing from a Fireball but the full damage from a Ring of Fire.

* **The type bits in the code count, not those in the table.** Meteorite passes 0x42 (table 0x20), Death 0x100 (table
  0x20), Earthquake 2 (table 0), Frost Storm 2 (table 0x80). **[H]**

---

## 7. The Avatar: learning and casting

**Spellbook.** The item is type 945 (0x3B1). The book is the window class `BookGump`; `BookGump::GoToPage` (42A570)
builds its pages (circles, rituals, glossary, reagents, moongates). A click on a known spell closes the book and casts it;
dragging it to the toolbelt makes a shortcut (`BookSpellEntry::OnMouse` (421590)). **[H]** The shortcut is an item of type
0x1593; when it is dropped outside the toolbelt it is destroyed.

**At the start of a new game** the Avatar knows spells 1-4 and the Bind ritual (`GameWindow::Init` (49D890)). The record
byte +0x25 is raised, never lowered, when a spell is bound: spell number divided by 4, without the remainder
(`BindRitual::Run` (65E4E0)). That is not the circle. **[H]** A cheat command teaches everything
(`KeyCommand_FillSpellbook` (42DDA0)).

**Learning a spell** needs the Bind ritual: a circle with five lit candles, the scroll, the reagents, the words of power and
enough cleansed shrines. **Learning a ritual** happens in conversations. Both are described in
[rituals-and-alchemy.md](rituals-and-alchemy.md). `NpcRecord::LearnSpell` (4F3740) sets the bit.

**Casting.** `AI_Avatar::Update` (417150) keeps the chosen spell at +0x240 and the flags of the cast at +0x244; the
target is looked up at the moment of casting. Spells with targeting value 2 start at once; the others ask for a target,
and for a point on the ground a marker of type 0x6F6 is made. **[H]**

**Items.**

* *Scrolls* (types 0x14D2-0x14FB, `Usecode_UseScroll` (63AAD0)) cast their spell and are used up.
* *Enchanted items* (class 0x1593, `Usecode_UseEnchantedItem` (63AB70)) cast the spell in the high half of property
  0x14, if it is 1-45. They are cast like a spell from the book: mana is paid. The low half is a number of charges, but
  the function that reads it (`ObjectHandle::GetEnchantCharges` (4C59A0)) has no callers: the charges are **never
  counted**. **[H]**
* *Potions*: Invisibility, Mana Breath, Cure, Light Heal and Infernal Armor. See
  [rituals-and-alchemy.md](rituals-and-alchemy.md#4-potions).

**Reagents** are not used by ordinary casts. Only binding and alchemy need them. **[H]**

---

## 8. NPCs and creatures that cast

* **Mages** (kind 39). `AI_Mage::InitSpells` (4DD000) reads the spell list from properties 0x72 and 0x73 of the placed creature and
  sorts the spells into lists by category. **[H]**
* **How a mage chooses** (`AI_Mage::ChooseSpell` (4DD940)). D is the distance to the target, R the range in the NPC
  record (+0x54), M the current mana. First each category gets a weight. The highest wins; ties go to the one named
  first. If the highest has no usable spell, only the categories **below it in this table** are still tried, so the mage
  may cast nothing although an attack spell is ready. **[H]**

  | Category | Weight | Best spell in it |
  |---|---|---|
  | 0 attack | D / R | largest (M / cost) x (mean damage / cost) |
  | 1 control | 1 - D / R | largest M / cost + half the sum of minimum and maximum damage |
  | 3 movement | 1.33 - 8D / 3R, kept within 0 and 1 | cheapest |
  | 2 healing | 1 - health / base health | as for attack, which is always 0: **no healing spell is ever chosen** |

  So a mage attacks from afar and uses control spells when the enemy is near. **Mages never heal**: a spell must score above 0, and
  healing spells have no damage in the table. A badly wounded mage, whose healing weight is the highest, casts nothing at
  that moment. Charm is in the attack category without damage, so it is never chosen either. The last spell of a category
  is left out about 60 % of the time if there is another. Category 5 is never used. A cheap attack spell scores better than
  a strong one, because the cost counts twice. Attack and control need a view of the target.
* **Casting** (`AI_Mage::CastSpell` (4DD490)): the mana is paid. After a spell 2-4 s of pause
  (`AI_Mage::OnSpellFinished` (4DD780)). **[H]**
* **The Guardian** (kind 56, `AI_Guardian::CastSpell` (4AE3B0)) chooses like a mage, but aims attacks on the Avatar at a random
  point up to 192 units off in both directions, unless object flag 0x4000 is set. **[H]**

| Creature | Spells | Function |
|---|---|---|
| Slasher Demon | always Lightning Bolt, free | `AI_SlasherDemon::OnAnimEvent` (5299F0) |
| Liche | Summon Undead (Zombie) while fewer than three of its minions live, else Lightning Bolt; half of the bolts go to the spot where the target stood | `AI_Liche::StartAttack` (4D4B20) |
| Zhah | the big stone (47) | `AI_Zhah::CastSpell` (4A2280) |
| Gazer | from its first eye Fireball, 1 time in 50 Ring of Fire; the other eyes use effects that are no spells | `AI_Gazer::FireEye` (4A5B90) |
| Demon | Summon Undead with another creature type: a hellhound, 1 time in 21 a goat | `AI_Demon::SummonMinion` (448E50) |
| Hellhound | Fireball; within 15 units it bites instead | `AI_Hellhound::StartAttack` (4AFE40) |
| Ice hound | Freeze, half the time at the spot where the target stands, which has no effect; within 20 units it bites | `AI_IceHound::StartAttack` (4BC860) |
| Zombie | if it was charmed, its two halves are charmed again | `AI_Zombie::SplitIntoParts` (5C14B0) |

* The Liche, Zhah, Gazer, demon and hounds fill up their mana before each spell, so mana never stops them. **[H]**
* **Dragons and winged gargoyles** use effects, not spells; see [enemy-ai.md](enemy-ai.md).

---

## 9. Data or code

| What | Where | Changeable without patching the exe |
|---|---|---|
| Spell number, mantra, category, targeting, damage type, min/max damage, mana cost, drain rate | immediate arguments in `SpellManager::BuildSpellTable` (5ECE90) | No (exe patch; the 47 calls are one block) |
| Display names, circle headings, ritual text | `static/misctext.flx` (records 100-179) | **Yes** |
| Mantras, "Spell Fizzle" etc. | literals in the exe | No |
| Circle of each spell | `SpellManager::GetSpellCircle` (5F0C20) (a switch) | No |
| Spell for each scroll type | `SpellManager::GetSpellOfScrollType` (5F0220) (a switch) | No (but the scroll item types and names are in `TYPES.DAT` / `TYPENAME.FLX`) |
| Which spell an enchanted item casts | property 0x14 (high 16 bits) on the placed object or template | **Yes** (map data) |
| Which spells a creature knows | properties 0x72 and 0x73 on the placed NPC object; bit n = spell n | **Yes** (map data) |
| A caster's mana pool, Int | `runtime/NPC.FLX` +0x3A/+0x3C, +0x30 | **Yes** (new games only; saved games hold their own copy) |
| Avatar's known spells | record +0x118 (saved); set by the Bind ritual and by conversations | No (the conversations are code too) |
| Element blocks (flags 0x16D-0x171) and freed circles (flags 2, 0x31, ...) | global trigger flags, set by scripts | **Yes** (trigger scripts) |
| Damage resistance per creature kind | multiplier table written by start-up code (`EXE-RESEARCH.md`) | via exe patch |
| Effect visuals | `Effect_BuildSpell` (5F5CB0), the effect builder at 60CBE0, animation data | not examined |
| Durations (45 s, 30 s, 120 s ...), radii (70, 75, 128 ...) | immediates in each spell's constructor or update | No |
