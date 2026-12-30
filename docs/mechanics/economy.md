# Ultima IX: gold, shops and prices

What things cost in Ultima IX: Ascension, what traders pay, where gold comes from and where it goes. Read out of the
program, the shop lists (`static/BOOKS-EN.FLX`) and the maps. None of it was tried in the running game. This page gives
away little of the story; [quests-and-characters.md](quests-and-characters.md) tells all of it.

Tags: **[H]** read directly in the code or the data at the place given; **[M]** read, but the meaning is inferred; **[L]** a guess.
A number in brackets such as (236) is a **story flag**: a number the game remembers
([explained here](quests-and-characters.md#2-story-flags-and-where-they-live)). Addresses are hexadecimal.

Contents
1. [The short version](#1-the-short-version)
2. [Gold](#2-gold)
3. [How a trade works](#3-how-a-trade-works)
4. [Who buys what](#4-who-buys-what)
5. [All shops](#5-all-shops)
6. [Prices from town to town](#6-prices-from-town-to-town)
7. [Other ways to spend gold](#7-other-ways-to-spend-gold)
8. [What can be earned](#8-what-can-be-earned)
9. [Mistakes in the shops](#9-mistakes-in-the-shops)

---

## 1. The short version

* You can carry at most **9999 gold**.
* Prices are fixed numbers in lists. Goodness, attributes, haggling and the time of day change nothing.
* Only Minoc really changes its prices: it gets cheaper once its shrine is cleansed.
* You always sell at a heavy loss, roughly a tenth of the price. **Gems and jewelry** are the exception: they are worth picking up, and Cameron in Britain pays most.
* The large costs are the trainers: together 17,150 gold.

## 2. Gold

Gold is one stack (type 0x38C) that needs no place in the backpack. `Gold_GetAvatarAmount` (4AD2F0) reads it. **[H]**

* The limit is 9999 (`Gold_GetAvatarRoom` (4AD430)). When you pick up more, the pile is split and the rest stays (`Gold_SplitForAvatar` (4AD550)).
* If a person gives you gold and it does not fit, it falls to the ground (`ConversationProcess::GiveItemQuantity` (61A920)).
* When you pay a person, that person receives the gold only if they already carry some. Otherwise it vanishes. The same function does this.
* Gold in the world has several looks, from one coin to a heap, but all of it becomes the same gold.

## 3. How a trade works

A shop is a page of text: type number, name and price of each thing. The trade window is the ordinary book window with such a page.
`BookGump_OpenBuyMenu` (42EC40) opens it for buying, `BookGump_OpenSellMenu` (42EBC0) for selling. **[H]**

**Buying** (`BookGump::BuildBuyPage` (42C830), `BookGump::ConfirmTrade` (42E780), `Shop_BuyItems` (430B60)) **[H]**

* You need the whole sum, and as many free places as things you buy (`Inventory_GetFreeSlots` (431F80)). Arrows need a place in this
  count too, although they go to the quiver.
* A bought thing goes into the backpack; if that fails onto the belt; if that fails on the ground.
* The stock never runs out.

**Selling** (`BookGump::BuildSellPage` (42D2A0), `Shop_SellItems` (431000)) **[H]**

* A trader has a second list for this. You see only the things that are on it and that you carry.
* If you carry nothing from the list, the person does not even offer to buy (`Shop_CanSellAnything` (42EA10)).
* What you wear cannot be sold. Of several equal things the one in the backpack goes first, then the one on the belt, then those in bags.
* Sold things are gone. You cannot buy them back.
* Gold above the limit falls to the ground.

## 4. Who buys what

Every number is gold for one piece. **[H]** (the lists named in section 5)

**Gems: only Cameron buys them** (`CameronConversationProcess::Run` (706B00))

| Gem | Raw | Cut | Found in Britannia: raw, cut |
|---|---|---|---|
| Diamond | 500 | 600 | 3, 3 |
| Emerald | 250 | 300 | 8, 2 |
| Sapphire | 225 | 275 | 6, 2 |
| Ruby | 150 | 200 | 7, 4 |
| Amethyst | 75 | 100 | 7, 5 |
| Topaz | 40 | 60 | 8, 1 |

The four Kiran Stones bring 100 each. The three *unpolished* stones are not for sale: Cameron cuts them for the lighthouse.

**Jewelry and household things**

| Thing | Cameron | Bailey, Irene after Sacrifice, James, Lorence | Grond | Old Jak | Irene before Sacrifice | Herzog |
|---|---|---|---|---|---|---|
| Emerald Necklace | 400 | 250 | 225 | 230 | 150 | 100 |
| Gold Necklace | 250 | 125 | 120 | 110 | 75 | 75 |
| Silver Necklaces | 120, 100 | 75, 50 | 70, 50 | 65, 40 | 30, 25 | 35, 25 |
| Emerald, Golden, Ruby Bracelet | 350, 275, 200 | 175, 125, 100 | 160, 120, 90 | 160, 110, 85 | 100, 75, 50 | 75, 75, 46 |
| Silver and Gold Bracelet | 150 | 75 | 0 | 65 | 30 | 43 |
| Ruby, Gold, Large Silver, Silver Ring | 175, 125, 75, 50 | 75, 60, 35, 20 | 70, 60, 35, 20 | 65, 50, 30, 15 | 25, 30, 10, 10 | 32, 16, 13, 9 |
| Sextant | – | 50 | 50 | 50 | 25 | 25 |
| Powder Keg | – | 25 | 25 | – | 10 | 5 |
| Yellow Potion | – | 10 | 15 | 12 | 5 | 5 |

Food, torches, buckets and flasks bring 1 to 4 gold.

**Arms and armor**

| Thing | Olwyn, Rupert, Vaclav later | Vaclav before Sacrifice | Herzog |
|---|---|---|---|
| Chain: chest, leggings, arms, boots, coif, gauntlets | 140, 110, 80, 45, 45, 35 | 120, 80, 65, 20, 20, 20 | 64, 38, 33, 7, 9, 8 |
| Plate: chest, leggings, arms, boots, helm, gauntlets | 300, 240, 170, 100, 100, 70 | 220, 160, 90, 80, 80, 50 | – |
| Bone: chest, leggings, arms, boots, helm, gauntlets | 270, 215, 150, 90, 90, 65 | 150, 100, 75, 45, 45, 30 | – |
| Blackrock: chest, leggings, arms, boots, helm, gauntlets | 255, 200, 140, 85, 85, 55 | 180, 100, 100, 65, 45, 25 | – |
| Wyrmguard: chest, leggings, arms, boots, helm, gauntlets | 180, 140, 100, 60, 60, 40 | 130, 100, 70, 40, 40, 20 | – |
| Glass Sword | 1000 | 500 | 150 |
| Blackrock Sword | 700 | 600 | 345 |
| Flaming Sword | 300 | 150 | 56 |
| Gringolet | 100 | 60 | 32 |
| Mage Shield, Kiran Shield, Kite Shield | 150, 50, 40 | 75, 25, 25 | 24, 12, 13 |
| Bladed Staff, Scythe, Two Handed Sword, Mace, Warhammer, Claymore | 50, 40, 32, 30, 28, 25 | 25, 20, 15, 15, 15, 10 | 11, 9, 8, 7, 4, 7 |
| each magic piece (Arms of the Magi, Chest of the Troll, Gauntlets of Fury, Helm of Radiance, Leggings of Sentri) | 10 | 5 | – |
| Swamp Boots | 10 | 5 | 1 |

The rare magic pieces bring almost nothing. Ordinary weapons bring 3 to 40. Daggers cannot be sold to a smith; that line is switched off in the list, as are Ginwoo and four magic weapons. Olwyn, Rupert and Vaclav do not take pirate clothes either.

**Magic**

| Thing | Nicodemus, Elena later, Grond | Elena before Sacrifice |
|---|---|---|
| Potions: Red, Yellow, Orange, Blue, White, Black, Purple | 15, 15, 20, 30, 50, 50, 75 | 8, 8, 10, 15, 25, 25, 25 |
| Garlic, Ginseng, Spider Silk, Sulphurous Ash | 8, 8, 8, 8 | 5, 5, 5, 5 |
| Blood Moss, Black Pearl, Mandrake Root, Nightshade | 10, 12, 20, 25 | 5, 6, 10, 15 |
| Scrolls of low circles, for example Light, Cure, Fireball | 15, 25, 53 | 7, 15, 25 |
| Scrolls of middle circles, for example Freeze, Levitate, Invisibility | 65, 80, 100 | 30, 40, 50 |
| Scrolls of high circles, for example Teleport, Summon Demon, Earthquake, Inferno | 195, 205, 300, 305 | 100, 100, 150, 150 |

**Bows** (Leon, Sergio): Siege Bow 50, Longbow 25, Target Bow 10, Novice Bow 8. Raliegh buys nothing.

## 5. All shops

"Lists" are the numbers the conversations use; the text itself is one record earlier in `BOOKS-EN.FLX`. All prices were read from the lists by a script. **[H]**
In Minoc the first price is the one before Sacrifice is cleansed (236), the second the one after.

| Town | Shop | Function | Lists buy / sell | Goods and prices in gold |
|---|---|---|---|---|
| Britain | Olwyn, smith | `OlwynConversationProcess::Run` (6EBCB0) | 188, 189 / 190, 191 | Short Sword 35, Spiked Club 60, Mace 150, Hand Axe 130, Staff 55, Leather Arms 85, Leather Boots 50, Leather Chest 150, Leather Gauntlets 35, Leather Cap 50, Leather Leggings 120, Steel Buckler 60. **After the voyage to Terfin (flag 12) also:** Chain Arms 510, Chain Boots 300, Chain Chest 900, Chain Gauntlets 210, Chain Coif 300, Chain Leggings 720 |
| Britain | Leon, bows | `LeonConversationProcess::Run` (6F5A30) | 192 / 193 | Novice Bow 80, Arrows (10) 6 |
| Britain | Nicodemus, magic | `NicodemusConversationProcess::Run` (6EEBD0) | 194 / 195 | Black Pearl 200, Blood Moss 140, Garlic 100, Ginseng 100, Spider Silk 100, Sulphurous Ash 100, Blue Potion 250, Orange Potion 200, Red Potion 150, Yellow Potion 150. Only after he is freed (83) |
| Britain | Bailey, outfitter | `BaileyConversationProcess::Run` (7073D0) | 196 / 197 | Torch 4, Sextant 500, Lantern 48, Cannonball 322, Bandages 10 |
| Britain | Dara, tavern | `DaraConversationProcess::Run` (704B30) | 198 / – | Mug of Ale 4, Bottle of Gin 8, Bottle of Rum 10, Bottle of Wine 15 |
| Britain | Jastral, baker | `JastralConversationProcess::Run` (6FCA70) | 187 / – | Bread 3, Apple Pie 5, Muffin 2, Cake 11 |
| Britain | Cameron, gem cutter | `CameronConversationProcess::Run` (706B00) | – / 220 | buys only, see section 4 |
| Paws | Hayley, healer | `HayleyConversationProcess::Run` (6B99A0) | 199 / – | Red Potion 175, Yellow Potion 175. Only after Compassion (2) |
| Moonglow | Phillipa, magic | `PhillipaConversationProcess::Run` (6BFB10) | 179 / – | Black Pearl 100, Blood Moss 140, Garlic 100, Ginseng 100, Spider's Silk 100, Sulphurous Ash 100, Lightning Scroll 500, Ethereal Sight 300, Cure Scroll 200, Fireball Scroll 500, Health Potion 50, Invisibility Potion 75, Cure Potion 40 |
| Yew | James, provisions | `JamesConversationProcess::Run` (69E420) | 177 / 207 | Torch 30, Lantern 25, Candle 10, Freeze Scroll 400, Frost Storm Scroll 600, Broad Sword 100, War Hammer 110, Great Axe 200, Dagger 40 |
| Yew | Lucy, tavern | `LucyConversationProcess::Run` (69C5F0) | 178 / – | Ale 20, Jean Paul's Finest 40, Whiskey 10, Dark Ale 25, Lucy's Surprise 45, Britannian Rum 35, Ol' Yew Wine 35 |
| Yew | Raliegh, bows | `RalieghConversationProcess::Run` (69B330) | 180 / – | Novice Bow 50, Target Bow 150, Longbow 550, Arrows (10) 5 |
| Minoc | Vaclav, smith | `VaclavConversationProcess::Run` (6CA150) | 216, 218 / 343, 225 | Chain Arms 765 / 560, Chain Boots 450 / 330, Chain Chest 1350 / 990, Chain Gauntlets 315 / 230, Chain Leggings 1080 / 790, Chain Coif 450 / 330, Mace 262 / 192, Warhammer 525 / 385, Dum Dum Staff 300 / 220, Target Bow 195 / 145. Once: Gypsy Breastplate 1000 (list 418) |
| Minoc | Irene, provisions | `IreneConversationProcess::Run` (6D0D70) | 212, 214 / 344, 221 | Torch 10 / 6, Oil Flask 12 / 8, Sextant 750 / 550, Booze 15 / 5, Lantern 75 / 55, Bread 10 / 4, Cake 20 / 15, Jade Bracelet 250 / 250 |
| Minoc | Elena, magic | `ElenaConversationProcess::Run` (6D32A0) | 208, 210 / 342, 222 | Blood Moss 210 / 150, Garlic 150 / 110, Ginseng 150 / 110, Mandrake Root 675 / 500, Black Pearl 300 / 220, Spider Silk 150 / 110, Sulphurous Ash 150 / 110, Telekinesis Scroll 700 / 500, Light Heal Scroll 225 / 165, Cure Scroll 375 / 220, Red Potion 225 / 165, Yellow Potion 225 / 165, Blue Potion 375 / 275, Black Potion 750 / 550, White Potion 750 / 550, Purple Potion 1125 / 825, Orange Potion 330 / 220 |
| Trinsic | Rupert, smith | `RupertConversationProcess::Run` (6AFDE0) | 201 / 202 | Broadsword 440, Scythe 560, Claymore 780, Plate Arms 1700, Plate Boots 1000, Plate Chest 3000, Plate Gauntlets 700, Plate Helm 1000, Plate Leggings 2400 |
| Trinsic | Lorence, provisions | `LorenceConversationProcess::Run` (6B4410) | 206 / 207 | Trout 10, Bread 6, Onion 4, Torch 6, Sextant 490, Lantern 52, Levitate Scroll 825, Earthquake Scroll 3050 |
| Trinsic | Sergio, bows | `SergioConversationProcess::Run` (6AF050) | 203 / 204 | Longbow 260, Siege Bow 510, Arrows (10) 8 |
| Trinsic | Synnovea, inn | `SynnoveaConversationProcess::Run` (6AD300) | 205 / – | Mug of Ale 4, Bottle of Gin 7, Bottle of Rum 11, Bottle of Wine 18; room key 150 |
| Valoria | Old Jak, everything | `OldJakConversationProcess::Run` (6A8D90) | 223 / 348 | Torch 5, Bandages 10, Yellow Potion 150, Orange Potion 200, Black Potion 500, Broadsword 205, Flaming Sword 3000, 2H Battle Axe 300, Bladed Staff 405, Daylight Scroll 600, Searing Rain Scroll 3000 |
| Buccaneer's Den | Herzog, everything | `HerzogConversationProcess::Run` (6DFC80) | 175 / 425 | Trout 11, Bread 7, Onion 5, Muffin 8, Gin 23, Chain boots 389, Leather Cap 99, Lantern 275, Torch 17, Oil Flask 167, Sextant 961, Cannonball 322, Scimitar 365, Cutlass 624, Hand Axe 387, Gnarled Staff 391, Two Handed Axe 795, Spiked Club 130, Create Reagents Scroll 745, Telekinesis Scroll 631, Fireball Scroll 876 |
| Buccaneer's Den | Warrick, magic arms | `WarrickConversationProcess::Run` (6D6A00) | 176 / – | Mandrake Root 200, Invisibility Scroll 1300, Mana Breath Scroll 1450, Blackrock Gauntlets 1900, Flaming sword 800, Frost Sword 2420 |
| Buccaneer's Den | Aneassa, tavern | `AneassaConversationProcess::Run` (6E37D0) | 162 / – | Mug of Ale 4, Bottle of Gin 8, Bottle of Rum 12, Bottle of Wine 7. Special: Serpent Venom 250 (list 428) |
| Terfin | Grond, everything | `GrondConversationProcess::Run` (667C00) | 224 / 347 | Orange Potion 200, Yellow Potion 150, Garlic 50, Ginseng 50, Sextant 500, Light Heal Scroll 150 |

Remarks **[H]**

* **Herzog** speaks of a special price for members of the Guild. There is none: everybody sees the same list.
* **Warrick** sells to anybody, not only to members. But when the Silver Serpent has been freed (59), he no longer trades.
* **Dara** sells normally until you are back from Terfin (12). From then on you must first pay 75 gold for debts that are not yours, each time you talk to Dara (see section 7). Once the false Avatar is dealt with (11), nothing can be bought here any more.
* **Vaclav** offers the Gypsy Breastplate only before Sacrifice is cleansed, and only until you own it (477).
* The names in the lists are sometimes wrong. Old Jak's "Broadsword" is the type the game elsewhere calls Cutlass, and the smiths mix up the same two when they buy.

## 6. Prices from town to town

There is **no price factor in the code**. Each shop has its own list, and the developers entered every price by hand. **[H]** What the lists show:

| Where | Compared with the others |
|---|---|
| Minoc before Sacrifice | about 1.36 times its later prices for nearly everything; Irene's drinks 3 times. It pays about half, for armor 45 to 85 % |
| Minoc after Sacrifice | about 10 % dearer than Britain and Moonglow |
| Buccaneer's Den, Herzog | the dearest of all for simple goods (Sextant 961, Lantern 275, Oil Flask 167), and he pays about a third of what others pay (10 to 60 %) |
| Yew, James | odd: arms are very cheap (War Hammer 110, elsewhere 385 and more), torches the dearest anywhere |
| Moonglow, Phillipa | by far the cheapest potions |
| Terfin, Grond | the cheapest Garlic and Ginseng (50) |

Good to know **[H]**

| Thing | Cheapest | Dearest |
|---|---|---|
| Yellow Potion (healing) | Phillipa 50 | Elena before Sacrifice 225 |
| Black Potion (invisibility) | Phillipa 40, see section 9 | Elena before Sacrifice 750 |
| Mandrake Root | Warrick 200 | Elena before Sacrifice 675 |
| Flaming Sword | Warrick 800 | Old Jak 3000 |
| Longbow | Sergio 260 | Raliegh 550 |
| Broadsword | James 100 | Rupert 440 |
| Two handed axe | James 200 | Herzog 795 |
| Sextant | Lorence 490 | Herzog 961 |
| Arrows, ten | Raliegh 5 | Sergio 8 |

## 7. Other ways to spend gold

**Trainers** ask between 250 and 5000 gold; the table is in [avatar-progression.md](avatar-progression.md#3-weapon-skills-and-trainers). All of them together cost 17,150 gold (16,650 if Old Jak is asked after the demons are slain).

**Everything else** **[H]**

| Person | Function | Gold | For |
|---|---|---|---|
| Rupert | `RupertConversationProcess::Run` (6AFDE0) | 7000 | a Blackrock Sword, with three pieces of Blackrock. While Honor is lost he keeps both (453). Later you get the sword and 2000 gold back (460) |
| Montego | `MontegoConversationProcess::Run` (6DB4F0) | 3000 | Katie's freedom |
| Keagan | `KeaganConversationProcess::Run` (6DC480) | 50, 150, 350 | three treasure maps |
| Keagan | the same | 250 | the sea charts (312) |
| Synnovea | `SynnoveaConversationProcess::Run` (6AD300) | 150 | a room key |
| Jade | `JadeConversationProcess::Run` (6DF660) | 100 | company |
| Dara | `DaraConversationProcess::Run` (704B30) | 75 | the debts of the false Avatar |
| Omar and Gabe | `OmarConversationProcess::Run` (6DAAD0) | 50 | passage without a fight |
| Bjorn | `BjornConversationProcess::Run` (6E21B0) | 50 | a password |
| Algar | `AlgarConversationProcess::Run` (6D4CF0) | 20 | each question |
| Guards of Minoc | `GenericMinocGuardConversationProcess::Run` (6D1F10) | 10, later 15 | passage |
| Ugh | `UghConversationProcess::Run` (6B7850) | 10 | the bridge, or a fight. He forgets that you have paid (his flag 755 is never set) |
| Jonah | `JonahConversationProcess::Run` (6DEC20) | **half of all you carry**, at least 1 | the sword Ginwoo |

To buy Ginwoo cheaply, come with little gold.

**Donations** **[H]**

* **Renald**, a beggar (`RenaldConversationProcess::Run` (6EA650)): 10 gold. The first gift adds 1 to your maximum mana (758).
* **Peg Leg Joe** collects for Paws (`PegLegJoeConversationProcess::Run` (6B8620)). You need at least 20 gold and gain 1 maximum mana, once (423), **but the gold is not taken**.
* The **Cathedral Funds** go back to Kimberly (`KimberlyConversationProcess::Run` (6F7890)): 1 maximum mana, no gold.

## 8. What can be earned

People hardly ever pay. These are all payments in the conversations: **[H]**

| Person | Function | Gold | For |
|---|---|---|---|
| Hans | `HansConversationProcess::Run` (6FF0C0) | 100 | the three lenses of the lighthouse (55, 56, 57) |
| Laszlo | `LaszloConversationProcess::Run` (6CE220) | 10 | his crystal ball |
| Rupert | `RupertConversationProcess::Run` (6AFDE0) | 2000 | part of your own money back |

So the money comes from the world:

* **Creatures** drop gold and gems. The amounts are in [loot-and-spawning.md](loot-and-spawning.md#3-the-loot-table).
* **Placed gold.** The map of Britannia holds about 13,500 gold in piles and chests. One more pile of 9000 lies beside a complete set of
  backpack, belt, journal and spellbook; it looks like a kit for testers **[M]**. A single dungeon map (number 26) holds 18,000 behind spikes and guards, and Destard about 2500. **[H]** (counted in the
  map files; whether every pile can be reached was not checked)
* **Gems.** Those lying about on Britannia are worth about 11,000 gold at Cameron's, those in Covetous **[M]** (map 19) about as much, those in Destard about 7400. Jewelry on
  Britannia adds about 9000 at Cameron's prices.
* **Trade for profit** hardly exists. The lists allow two cases, both by mistake; see the next section.

## 9. Mistakes in the shops

All of this follows from the lists and the code. **[H]** The effect in the game was not tried.

* **One ring, sold twice.** In eight selling lists the "Jade Ring" carries the type number of a copper necklace. One
  such necklace therefore shows up in two lines. If you sell both, you are paid twice, but only one necklace is taken:
  `Shop_SellItems` (431000) does not notice that the second is missing. Cameron pays 40 + 50 for it. At Grond the same
  happens with Yellow Potions, Garlic, Ginseng and flasks. A real Jade Ring has no buyer.
* **The Sextant without a price.** In the list of James and Lorence the second line for the Sextant has a quotation mark in place of the dollar sign. The
  reader runs on to the next dollar sign, so this line pays 30, the price of the cannonball after it, and cannonballs cannot be sold there at all. One Sextant can be sold through both lines for 80.
* **Phillipa's "Cure Potion"** for 40 is the Black Potion, like her "Invisibility Potion" for 75. Take the cheaper one. Nicodemus, Grond, and Elena once Sacrifice is cleansed, pay 50 for a Black Potion.
* **Oil Flasks** cost 8 at Irene's (12 before Sacrifice) and bring 16 at James' or Lorence's.
* **Grond** offers 0 gold for the Silver and Gold Bracelet, which others buy for 75.
* **Peg Leg Joe** has a second answer that was meant to take 1 maximum mana from you if you lie about having no money. It looks for the wrong type of thing (1 instead of
  gold) and never works.
* **Rupert** wants a day for the sword, but the test of the clock is wrong: the sword is ready at once, except between midnight and one o'clock.
