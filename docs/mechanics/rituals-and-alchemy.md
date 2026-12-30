# Ultima IX: rituals, reagents, potions, shrines and moongates

How the slower kind of magic works in Ultima IX: Ascension: binding a spell into the book, the nine rituals, alchemy,
the shrines and the moongates. Read out of the program; every statement names its function as `Class::Name` and its
address in hexadecimal. The names are ours. Most of this was not tried in the running game. There is no code in this
document. [spells.md](spells.md) describes the spells themselves and [items-and-use.md](items-and-use.md) the items and
their properties.

Tags: **[H]** read directly at the address given; **[M]** read, but the meaning is inferred; **[L]** a guess. Distances are
world units; the body of a person is about 35 units in radius and 128 high. Times are real time.

Words used here: a **type** is the number of a kind of object, written in hexadecimal (0x890 is a Black Pearl). A
**story flag** is one of 1024 small numbers (0 to 255, mostly used as yes or no) kept in the saved game. A **link** is a
number that ties objects of the map together.

Contents
1. [Reagents](#1-reagents)
2. [Binding a spell](#2-binding-a-spell)
3. [The nine rituals](#3-the-nine-rituals)
4. [Potions](#4-potions)
5. [The alchemy lab](#5-the-alchemy-lab)
6. [Shrines, glyphs and sigils](#6-shrines-glyphs-and-sigils)
7. [Moongates](#7-moongates)
8. [Fountains](#8-fountains)
9. [Oddities](#9-oddities)

---

## 1. Reagents

There are eight. Ordinary spells do not use them; you need them to bind a spell and to brew potions.

| Reagent | Type | Letter below | Brews |
|---|---|---|---|
| Black Pearl | 0x890 | P | black potion |
| Blood Moss | 0x891 | M | blue potion |
| Garlic | 0x892 | L | red potion |
| Ginseng | 0x893 | G | yellow potion |
| Mandrake Root | 0x894 | R | purple potion |
| Nightshade | 0x895 | N | nothing (green poison) |
| Silk | 0x896 | S | orange potion |
| Sulphurous Ash | 0x897 | A | white potion |

### Create Reagents

The spell Create Reagents makes **one** reagent. The ground under the caster decides which. The program has a table of
58 ground textures; each belongs to a group, and one reagent of the group is drawn with equal chances
(`SpellCreateReagents::ChooseReagent` (6508D0)). The number of the texture is not tested against the size of the table:
a texture beyond it reads what follows (UR-045 in the [code review](../CODE_REVIEW.md#53-medium)). **[H]**

| Ground textures in the table | One of |
|---|---|
| 25 | blood moss, garlic, ginseng, silk |
| 10 | blood moss, garlic, ginseng |
| 9 | sulphurous ash only |
| 7 | black pearl only |
| 5 | silk, blood moss, mandrake root |
| 2 | silk, nightshade, blood moss, garlic, ginseng |

Which texture looks like what was not looked up. By this table nightshade is the rarest: two textures, and there one time in
five. How often a texture is used on the maps matters too, and was not counted.

---

## 2. Binding a spell

The Avatar knows the four linear spells and the Bind ritual from the start. Every other spell must be bound.

**What you do**

1. Put the **scroll** of the spell and its **reagents** on the ground at a binding circle, within 70 units of its middle.
2. Light the five candles, or cast Ignite on the circle, which lights every torch and candle within 70 units.
3. Type the words of power of the spell. Capitals do not matter.

**What the program checks** (`BindRitual::CheckIngredients` (65DFC0)) **[H]**

* A binding circle (type 0x14C6) sets up its own five candles (0xB60), 62 units from the middle, the first time it appears
  (`Usecode_RitualCircleAppear` (65CD20)).
* Fire on the circle (`Usecode_DamageRitualCircle` (65CB30)) or lighting one of the candles (`Light_TurnOn` (6254E0))
  starts the ritual. With fewer than five burning candles it ends without a message.
* The spell's circle of magic must not be higher than the **number of cleansed shrines**
  (`Virtue_CountRestored` (4F4240)). Which shrines does not matter. So first-circle spells need one shrine.
* If a reagent is missing, all candles go out.

**The result** (`BindRitual::Run` (65E4E0)) **[H]**

* Right words: the spell is in the book. Scroll and reagents get a vanishing effect and are gone **[M]**.
* Wrong words: a cold event puts the candles out. Scroll and reagents stay, so you can try again.

### The recipes

The recipe is one byte in the spell table (`SpellManager::BuildSpellTable` (5ECE90)), one bit per reagent. **[H]** One of
each is enough. Spells 1-4 need none.

| Circle | Spell | Words of power | Reagents |
|---|---|---|---|
| 1 | Create Reagents | In Ort Ylem | all eight |
| 1 | Light | In Lor | Ash |
| 1 | Light Heal | Mani | Ginseng, Garlic, Silk |
| 1 | Lightning Bolt | Ort Grav | Ash, Pearl, Mandrake |
| 2 | Crystal Barrier | In Vas Ylem | Moss, Pearl, Mandrake |
| 2 | Infernal Armor | Uus Flam Sanct | Ash, Silk, Mandrake |
| 2 | Cure | An Nox | Ginseng, Garlic |
| 2 | Ethereal Sight | In Quas Wis | Silk, Mandrake |
| 3 | Telekinesis | Ort Por Ylem | Moss, Pearl, Mandrake |
| 3 | Fireball | Vas Flam Hur | Ash, Moss, Pearl, Mandrake |
| 3 | Fog | An Wis Hur | Garlic, Silk, Nightshade |
| 3 | Charm | An Xen Ex | Silk, Pearl, Nightshade |
| 4 | Wizard Eye | Por Ort Wis | Ash, Moss, Silk, Pearl, Nightshade, Mandrake |
| 4 | Day | Vas Lor | Ash, Mandrake |
| 4 | Freeze | Vas An Flam Grav | Ash, Pearl, Mandrake |
| 4 | Time Stop | An Tym | Garlic, Moss, Mandrake |
| 5 | Summon Undead | Kal Corp Xen | Moss, Silk, Nightshade |
| 5 | Levitate | Por Uus Ylem | Moss, Silk |
| 5 | Bolt of Flame | Vas Flam Por | Ash, Silk, Pearl, Mandrake |
| 5 | Full Heal | Vas Mani | Ginseng, Garlic, Mandrake |
| 6 | Meteorite | Kal Jux Ylem | Ash, Moss, Mandrake |
| 6 | Invisibility | Sanct Lor | Moss, Nightshade |
| 6 | Ring of Fire | Kal Por Flam Grav | Ash, Moss, Silk, Mandrake |
| 6 | Mana Breath | Ort Mani Hur | Ginseng, Silk, Mandrake |
| 7 | Death | Kal An Lor Corp | Ash, Pearl, Nightshade, Mandrake |
| 7 | Teleport | Ort Por | Moss, Silk, Mandrake |
| 7 | Summon Daemon | Kal Vas Corp Xen | Moss, Silk, Nightshade, Mandrake |
| 7 | Frost Storm | Vas An Flam Hur | Ash, Moss, Mandrake |
| 8 | Earthquake | Vas Por Ylem | Ash, Moss, Mandrake |
| 8 | Lightning Storm | Vas Grav Hur | Ash, Garlic, Pearl, Mandrake |
| 8 | Inferno | Vas Kal Flam Grav | Ash, Moss, Mandrake |
| 8 | Searing Rain | Vas Kal An Flam Jux | Moss, Mandrake |

Some recipes are the same (Telekinesis and Crystal Barrier; Lightning Bolt and Freeze; Meteorite, Frost Storm, Earthquake and
Inferno). That is no problem: the scroll says which spell is meant.

---

## 3. The nine rituals

They have numbers 37 to 45 in the spell table, but no cost and no damage. Learning one only writes it into the book. What
happens is done by objects and conversations.

| # | Ritual | Learned from | What does it |
|---|---|---|---|
| 37 | Sanctify | the Shrine of Compassion | section 6 |
| 38 | Bind | known at the start (Altomar teaches it too) | section 2 |
| 39 | Restoration | Mariah | meditation at a cleansed shrine (the program calls it "mana recover"), section 6 |
| 40 | Return | Nicodemus | the moongates (the program calls it "moongate"), section 7 |
| 41 | Spirit Speak | Myrea | Dupre's ghost **[M]**, below |
| 42 | Reunite Body and Spirit | Shamino's voice | Shamino's return, below |
| 43 | Summon Pyros | Malchir | below |
| 44 | Barrier of Life | nobody (Hawkwind has the lines, but nothing starts them) | below |
| 45 | Armageddon | nobody (the same) | below |

The teachers call `NpcRecord::LearnSpell` (4F3740) in their conversations. **[H]**

**Spirit Speak.** Drop Dupre's Ashes (0x158E) on the Shrine of Honor (0x139). His ghost appears, once
(`Usecode_DropDupresAshes` (65AC60)). **[H]**

**Reunite Body and Spirit.** After story flag 328 (`SHAMINO_FIRE_DESTROYED`), stand within 400 units of Shamino and, in any
order, read the Book of Truth (`Usecode_UseBookOfTruth` (65A490)), ring the Bell of Courage
(`Usecode_UseBellOfCourage` (65AA10)) and light the Candle of Love (`Usecode_DamageCandleOfLove` (65A6E0)). Then the game asks
for a mantra: that of Spirituality, "om". It sets story flag 256 (`SHAMINO_RESURRECTED`); any other word makes you start
again with the three things (`ResurrectShaminoRitual::Run` (65ED00)). **[H]**

**Summon Pyros.** Light a red candle (0x1566) within 128 units of a pentagram (0xE58). Around it must lie sulphurous
ash, silk, a demon skull (0x1565) and a piece of blackrock. The Avatar is taken to map 0x36, the place of Pyros
(`Usecode_DamageRedCandle` (65B2D0), `SummonPyrosRitual::Run` (65F410)). The code is meant to use up the ingredients,
but normally it does not. **[H]**

**Barrier of Life.** After story flag 280 (`POST_TERFIN`) each of the eight sigils can be dropped on a free pillar (0x1523)
(`Sigil_PlaceOnPillar` (65ADC0)). The pillar lights up. With eight lit pillars within 3000 units, story flag 302
(`LIFE_BARRIER_PREPARED`) is set (`LifeBarrierRitual::Run` (65F0D0)). Any sigil fits any pillar. **[H]**

**Armageddon.** It only plays a movie: number 7 if flag 302 is set, else number 6 (`SpellArmageddon::Run` (645FE0)). So
the ending depends on the Barrier of Life. **[H]**

---

## 4. Potions

A potion is a one-time item. Drinking it leaves an empty flask (0x31E), serpent venom an empty venom bottle (0x1645)
(`DrinkPotionProcess::GetEmptyContainerType` (62C9D0), `DrinkPotionProcess::ApplyEffect` (62CA20)). **[H]**

| Potion | Type | Effect |
|---|---|---|
| Black | 0x341 | Invisibility for 45 s |
| Blue | 0x342 | Mana Breath, 60 s of breathing under water |
| Green | 0x343 | poison of strength 10 |
| Orange | 0x344 | mana is set to the base maximum |
| Purple | 0x345 | invulnerable for 5 s |
| Red | 0x346 | ends poison and charm (Cure) |
| White | 0x347 | Infernal Armor for 45 s |
| Yellow | 0x348 | 30 health |
| Serpentwyne | 0xC3A | full health, full mana, no poison, no charm |
| Serpent Venom | 0x1644 | see below |

* **Serpent Venom** makes blows 10 % stronger for 30 s: the damage with weapons in the hand and with fists is multiplied by 1.1
  before the enemy's defence comes off (`NpcManager::ApplyMeleeDamage` (4F79D0), `NpcManager::ApplyNaturalDamage` (4F82F0));
  bows gain nothing (`NpcManager::ApplyBowDamage` (4F86B0)). Another dose adds 30 s, up to 60 s in all. At the end it costs 15 %
  of the health you have then, as magic damage (`SerpVenomEffect::~SerpVenomEffect` (6386F0)). Story flag 483 is set
  meanwhile, so people in the world can react to it **[M]**. **[H]** for the rest.
* **White** is of little use: see Infernal Armor in [spells.md](spells.md#circle-2).
* **Two purple potions** in a row can be worse than one. The first is made longer, but the second, no longer needed,
  ends and takes the protection away with it (`InvulnerabilityProcess::InvulnerabilityProcess` (63AD90)). The first
  gives it back in its next step only if **no** state flag at all is set on you (`InvulnerabilityProcess::Run`
  (63AF60)), and that is seldom so: a drawn weapon already sets one. So a second potion normally ends the protection at
  once ([UR-012](../CODE_REVIEW.md#ur-012), tried in the clang build). **[H]**

**Poison** is a stock of points. Every 8 s one point is used up and does 1 damage, so poison of strength 10 costs 10
health in 80 s, unless it is cured. New poison is added to the old, but never above the current health. Armor does not
help. The timer stops while a window pauses the game (`NpcManager::ApplyPoison` (4F9850), `NpcManager::UpdatePoison`
(4F9920), `NpcManager::CurePoison` (4F9900)). **[H]**

---

## 5. The alchemy lab

Put an empty flask, or a flask of water (0x15FB), and **one kind** of reagent on the lab (type 0x1611), then use the lab
(`Usecode_UseAlchemyLab` (62D680)). Things count within 64 units and up to 50 above the lab. **[H]**

* The reagent decides the potion; see the table in [section 1](#1-reagents). The flask becomes the potion, the reagent is gone.
* **Everything else gives a green poison potion**: nightshade, two or more kinds at once, or a flask with nothing. One of each
  reagent on the lab is lost.
* Serpentwyne and Serpent Venom cannot be brewed.

The mortar and pestle have no part in it: grinding a reagent puts a stand-in object beside it, and the reagent stays
(`UseMortarProcess::Run` (655970)). **[H]**

---

## 6. Shrines, glyphs and sigils

Each virtue has a shrine, a **glyph** (the rune from the column) and a **sigil** (the relic).

| Virtue | Mantra | Shrine | Glyph | Sigil | Story flag when cleansed | Link of the area |
|---|---|---|---|---|---|---|
| Compassion | mu | 0x123 | 0x1313 | Heart 0x135C | 2 | 0xFFFF |
| Honesty | ahm | 0x126 | 0x1319 | Writ 0x134A | 49 (0x31) | 0xFFFE |
| Honor | summ | 0x139 | 0x1314 | Chalice 0x1560 | 117 (0x75) | 0xFFFD |
| Sacrifice | cah | 0x03A | 0x1317 | Tear 0x155C | 236 (0xEC) | 0xFFFC |
| Humility | lum | 0x03C | 0x1315 | Crook 0x1578 | 164 (0xA4) | 0xFFFB |
| Valor | ra | 0x044 | 0x131A | Dagger 0x14A8 | 123 (0x7B) | 0xFFFA |
| Justice | beh | 0x033 | 0x1316 | Quill 0x1584 | 249 (0xF9) | 0xFFF9 |
| Spirituality | om | 0x03B | 0x1318 | Ankh 0x14AB | 222 (0xDE) | 0xFFF8 |

**[H]** Table 0x7A7AF8, `MoongateTable::MoongateTable` (65B840); the names of the flags are in the program.

**Cleansing.** Around each shrine lies an invisible area. Put the right glyph and the right sigil into it
(`Usecode_TouchTriggerArea` (632C40)). One of them alone runs script 3 of the area, both together script 2. The script starts
the scene (`ShrineCleansing_Start` (630EC0), `ShrineCleansing::Run` (62FF00)). Taking a thing away again undoes its half. **[H]**

**The reward** (the shrine conversations, for example `ShrineCompassionConversationProcess::Run` (6E74D0)) **[H]**

* +10 maximum mana and +10 maximum health, and
* one more point of Strength, Dexterity or Intelligence, as you choose. No attribute goes above 3. If all three are at 3 you get
  10 more maximum mana instead.
* Strength also adds 30 maximum health, Intelligence 10 maximum mana (`NpcRecord::IncreaseStrength` (4F40A0),
  `NpcRecord::IncreaseIntelligence` (4F4120)).
* Each cleansed shrine opens one more circle of magic (section 2) and its moongate (section 7).

**Meditation.** At a cleansed shrine you can meditate with its mantra; you have three tries. The right one fills health and mana and ends
poison (`ManaRecoverRitual::Run` (65D580)). It works the same in all eight. **[H]**

---

## 7. Moongates

The Orb of the Moons (0x1595) opens a gate at a circle of stones. The game asks for the mantra of the shrine you want to go
to (`MoongateInputProcessor::Run` (65BB90)). **[H]**

* The gate opens only if the **shrine you name is cleansed**. The table is the one in section 6.
* It takes 2 s. The orb on the ground is put back into the inventory by itself (it is deleted there and a new one made).
* Only the Avatar can go through (`Usecode_TouchMoongate` (6336A0)). You arrive turned by 180 degrees.
* If the gate leads to the place where it stands (within 256 units), it just closes.
* Seven gates lead to map 9, Britannia **[M]**; that of Spirituality leads to map 0x16.
* A gate without a goal runs the script of a marker (type 0x46E) within 384 units; this is a hook for map makers.
* Property 0x3D of the gate object holds the goal (1-8), property 0x41 its effect; story flag 349
  (`MOONGATE_DESTINATION`) gets a number from 1 to 6 that belongs to the goal; some gates share a number. It is set to 0
  when a gate closes because it leads to its own place.

---

## 8. Fountains

What a drink does is set by option bits of the fountain (`Usecode_UseFountain` (6389A0)). The types are 0x745, 0x755 and 0xC78. **[H]**

| Bits (mask 0x1C000) | Effect |
|---|---|
| 0 | none |
| 0x4000 | health + 20 % of the maximum |
| 0x8000 | none, with a text that says so |
| 0xC000 | poison of strength 10 |
| 0x10000 | only runs its script |
| 0x14000 | mana + 20 % of the maximum |

There is no limit: a good fountain can be used again and again. All but the plain-script kind run their script as well.

---

## 9. Oddities

* `DrinkPotionProcess` has four drinking animations of its own that are never played; the one you see comes from the
  general use of things in the world (`PlayerControl::StartUseAnimation` (525A40)).
* Binding compares the typed text only with the words of power of the scroll that lies there. A typed word cannot bind another spell.
* Of the ritual entries in the spell table, those of 40-44 are mixed up; see the notes in [spells.md](spells.md#the-table).
* A potion or a meditation fills mana only to the **base** maximum. A temporary bonus, such as that of the Kiran Shield,
  stays empty **[M]**.

**Open:** which ground texture is which in the table of Create Reagents; whether the ritual entries in the book do anything when you
click them; the exact place names of the moongates; the flags that the shrine conversations need before the cleansing.
