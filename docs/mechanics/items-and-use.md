# Ultima IX: items and what happens when you use them

What the things in the world of Ultima IX: Ascension do, how you carry them, and the numbered properties with which the
map makers set them up. Read out of the program; every statement names its function as `Class::Name` and its address in
hexadecimal. The names are ours, except those of the properties, which the program holds. Most of this was not tried in
the running game. There is no code in this document. Potions, reagents, shrines and moongates are in
[rituals-and-alchemy.md](rituals-and-alchemy.md); spells in [spells.md](spells.md).

Tags: **[H]** read directly at the address given; **[M]** read, but the meaning is inferred; **[L]** a guess. A paragraph
that names its function and has no tag is **[H]**. Distances are world units. Times are real time; one minute of game time is 9000 clock
units, which is 9 seconds.

Contents
1. [How a thing works](#1-how-a-thing-works)
2. [Carrying things](#2-carrying-things)
3. [Gold, arrows and trade](#3-gold-arrows-and-trade)
4. [Food, bandages, cooking and water](#4-food-bandages-cooking-and-water)
5. [Torches, lanterns and candles](#5-torches-lanterns-and-candles)
6. [Containers, doors and keys](#6-containers-doors-and-keys)
7. [Levers, buttons, plates and other switches](#7-levers-buttons-plates-and-other-switches)
8. [Things that move](#8-things-that-move)
9. [Breaking things, fire and traps](#9-breaking-things-fire-and-traps)
10. [Books, signs, maps and instruments](#10-books-signs-maps-and-instruments)
11. [Digging and other things that do nothing](#11-digging-and-other-things-that-do-nothing)
12. [All object properties](#12-all-object-properties)
13. [Items in trigger scripts](#13-items-in-trigger-scripts)
14. [Known bugs](#14-known-bugs)

---

## 1. How a thing works

Every object has a **type**, a number (0x890 is a Black Pearl; numbers below 0x200 are people and creatures). Every type belongs to
a **class**, which is the number of another type: the copper key 0x365 has class 0x23D, the gold key. What a thing does is decided
by events. For each event the program looks for a handler of the type, then of its class, then for a general one
(`Usecode_SendEvent` (624370)). The table is made at the start from lists in the program
(`Usecode_BuildHandlerTable` (623D60)), so a new kind of usable thing cannot be added by data alone.

| Event | When |
|---|---|
| 0 | the thing is examined **[M]** |
| 1 | a question from the program (used by the crystal ball and the round shield) **[M]** |
| 2 | a trigger script sends it an order |
| 3 | it is used |
| 4 | something touches it or stops touching it |
| 5 | it comes into the loaded world or leaves it |
| 6 | it is hit by damage, fire or cold |
| 8 | it is put on (`NpcRecord::Equip` (4F0530)) |
| 11 | the player lets go of it (`ItemDrag::Drop` (44EDC0)) |
| 12 | it has been dropped and lies there (`Item_FinishDrop` (44CD40)) |

A thing with no use handler can still be usable: if it has property 0x3E (a trigger), using it runs its script
(`GameObject::IsUsable` (4C19C0)).

**Using.** When the Avatar uses such a thing in the world, a movement comes first (drinking for potions, eating for food
and bandages, reaching for the rest), then the event (`GameObject::Use` (4BEE70)). The event follows 200 ms after the
start, for food and bandages 1000 ms (`PlayerControl::StartUseAnimation` (525A40)). Chairs, beds and bags skip the
movement.

**Flags.** Each object has 32 yes/no flags. The ones that matter here:

| Flag | Meaning |
|---|---|
| 0x1 | fixed: cannot be taken, has no properties |
| 0x2 | solid **[M]** |
| 0x10 | loaded and active |
| 0x200 | lies in an inventory |
| 0x400 | temporary, vanishes when the area is unloaded |
| 0x1000 | translucent; property 0x20 says how much. With 0xFF there it is invisible, and Ethereal Sight can show it (`Object_GetTranslucency` (54D1E0), `SpellEtherealSight::Run` (64CFC0)) |
| 0x4000 | on, open or running (chest, lever, valve, torch) |
| 0x8000 | locked, or a second state |
| 0x10000 | an option, different for each class |
| 0x20000 | door is open; light has burned before |
| 0x40000 | an invisible zone or template, not drawn |

---

## 2. Carrying things

**Can it be taken?** (`GameObject::CanTakeItem` (4C0F60))

* It must not be fixed, its weight byte must be below 254, and it needs an inventory picture (from `static/TYPENAME.FLX`; picture
  0x1B81 means none).
* The carrier needs a free place.

**Can it be dragged?** (`Item_CanDrag` (44CB20)) Not if it is a creature, is fixed, has weight byte 255 or has property 0x58; and not while the
Avatar is dead or in a scene.

**Places** (`Container_GetItemLimit` (4401D0), window table 0x7A1A20)

| Carrier | Places |
|---|---|
| Backpack of the Avatar | 20 (5 columns, 4 rows **[M]**) |
| Toolbelt | 12, in groups of four |
| Bag (0x926) | 9 (3 x 3) |
| Any other person | 10 |
| Chests, boxes and everything else | none: you can take things out but not put them in |

A bag does not go into a bag. A chest refuses everything, except a thing marked as lying on the toolbelt (property 0x70 = 1): a type without an entry in the table has the limit -1, perhaps meant as "no limit" **[M]**, but `GameObject::CanTakeItem` (4C0F60) wants at least 1. Not tried in the game.

**No weight limit.** Every type has a weight byte w, and the weight is 10 to the power of w / 32: 0 weighs 1, 32 weighs 10, 64 weighs 100, 96
weighs 1000. A container adds its contents (`GameObject::GetWeight` (4BEB60)). But all callers are pushes, explosions and
the physics of falling. What you carry never slows you down by this number. **[M]** (from the list of callers)

What does **not** take a place: things on the toolbelt (property 0x70 = 1), and things worn, held or kept by the interface (property 0x74 = 1).
Gold and arrows go to their own stacks.

**Where a new item goes** (`Item_GiveToAvatar` (44D8F0)): toolbelt or backpack first, then the backpack button, then a bag inside the
backpack. If all are full it lies on a nearby surface marked with an object of type 0x1692 (within 768 units), else on the ground.
A dropped item is tried at growing distances until it fits **and** can be seen from the Avatar, so it does not land behind a wall
(`ObjectHandle::PlaceNear` (44D220), `Item_TryPlaceInView` (44D6A0)).

**Toolbelt**

* Using a weapon from the belt swaps it with the one in the hand. The first item that comes free takes its place on the belt, others go to the
  belt, the backpack or, if all is full, **to the ground without a message**
  (`ToolbeltGump::OnEquipDone` (5CBE60), `ToolbeltGump::PutItemAway` (5CC030)).
* A spell on the belt is an item of class 0x1593. Dropped anywhere else it is destroyed at once
  (`ItemGump::DestroyBoundSpell` (5CD8D0), `ItemDrag::Drop` (44EDC0)). You can make a new one from the book.
* When a scroll or spell is used from the belt, property 0x71 notes which of two ways of casting applies. It is 1 if the item was used with a **number key** and no container window was open: the thing under the mouse is then the target at once. Otherwise it is 0, all container windows close and the player picks a target (`ToolbeltGump::UseItem` (5CB950)). **[H]**

**Screen buttons.** Spellbook, journal, backpack, compass and the toolbelt itself are items too. Picked up, they become a button on the screen
(`InterfacePanel::GetElementForItem` (5AEA40), `Item_StoreInInterface` (44CF80)).

**The first of its kind.** The first time you take an item of certain types, the journal gets a note with a fanfare. A note
in property 0x5A of the object is used first, once (`InterfacePanel::SignalItemTaken` (5AEC30)).

---

## 3. Gold, arrows and trade

* The Avatar carries at most **9999 gold** and **999 arrows**. What is too much stays as a pile on the ground
  (`Gold_SplitForAvatar` (4AD550), `Arrows_SplitForAvatar` (4AD970)). Other stacks can hold 268,435,456
  (`ObjectStore::ChangeQuantity` (4CE630)).
* Arrows go into the quiver if it is empty, else onto the stack there.
* Gold and arrows inside a bag you pick up move to your stacks by themselves (`Container_TakeGoldAndArrows` (44DB10)).

**Trade** (`BookGump::BuildBuyPage` (42C830), `BookGump::ConfirmTrade` (42E780))

* A shop list is a text with at most 100 lines of type, name and price. There is no haggling, and karma plays no part.
* Buying needs the gold and as many free places as you buy things (`Inventory_GetFreeSlots` (431F80)); arrows count as well,
  though they go into the quiver.
* You can sell what is in the backpack, on the belt and in bags, but not what you wear or hold (property 0x74)
  (`Inventory_ListItemTypes` (431AA0)). The order is: backpack, belt, bags (`Shop_SellItems` (431000)). So a second sword in the pack goes
  before the one on the belt.
* Gold from a sale above 9999 falls to the ground.

---

## 4. Food, bandages, cooking and water

| Thing | Effect | Function |
|---|---|---|
| Food (40 types) | 1-5 health, item gone | `Usecode_EatFood` (5E8D40) |
| Wine, whiskey, gin, rum, ale | 1-5 health, item gone | `Usecode_DrinkAlcohol` (5E8E70) |
| Clean bandages 0xC35 | 5-10 health, one used | `Usecode_UseBandages` (5E8CA0) |
| Dirty bandages 0xC36 | 1 health, one used | same |
| Poisoned bread 0x1311 | 5 points of poison; the bread **stays** | `Usecode_EatPoisonedFood` (5E8DD0) |

All values are about equally likely. Once in 32,768 times the result is one higher: 6 health from food, 11 from bandages.

**Baking.** Drop one thing on the other, or use the flour or water with the pan within 64 units.

| You have | Add | You get |
|---|---|---|
| Bread pan 0x1277 | flour | pan of flour 0x15F8 |
| Bread pan 0x1277 | flask of water 0x15FB | pan of water 0x15F9 |
| Pan of flour | flask of water | dough 0x15F7 |
| Pan of water | flour | dough |
| Dough | two eggs, one after the other | dough prepared to become something else in the heat **[M]** |

(`Usecode_DropFlaskOfWater` (5EAA60), `Usecode_UseFlaskOfWater` (5EAC20), `Usecode_DropFlour` (5EAE00),
`Usecode_UseFlour` (5EAFB0), `Usecode_DropEgg` (5EB1A0)). Using a sack of flour never empties it. The step in the oven
was not found in these handlers.

**Water.** An empty flask (0x31E) or bucket (0x2FA) is filled when it is dropped below the surface of water, but only for two of the kinds of water (0 and
3) (`Usecode_DropFlask` (5EA590), `Usecode_DropBucket` (5EA410)). A flask also fills in the water of the fountains 0x747 and 0x756.
A sink fills the first empty flask or bucket within 64 units (`Usecode_UseSink` (5EA8E0)).

---

## 5. Torches, lanterns and candles

* **Lanterns** (0x23E, 0x35F; lit 0x23F, 0x360) burn **600 s**, a **torch** (0x240) **240 s**. The first time one is lit in the hand it gets the full time
  (`AvatarTorch::StartBurning` (419D70)).
* The time left is property 0x07, in seconds. Putting the light away saves it.
* It loses half a second of fuel every half second of real time, and never more than that in one frame. So a long pause of the program costs almost nothing.
* In the last 15 s the light shrinks. An empty lantern goes back to its unlit type.
* **Swimming or diving puts it out at once and uses up all of the fuel** (`AvatarTorch::Run` (41A3C0)).
* An empty lantern cannot be lit again: taking it in hand lights it only if property 0x07 is above 0 (`NpcRecord::Equip` (4F0530)). No handler
  refills it; the oil flask has an empty one (`Usecode_UseOilFlask` (623040)).
* Two lights side by side do not make a place brighter than one; lights are averaged **[M]** *(from the notes, not read again)*.

**Lights in the world.** Fire or lightning lights them, cold puts them out (`Usecode_DamageLight` (624CE0)). The torches 0x240 and 0x3B7 have a
limit of 240 s, and a lantern that has burned before (flag 0x20000) one of 600 s; all others burn forever (`Light_GetTypeInfo` (624D60)). Orders from scripts: 0 change, 1 off, 2 on, 4 flicker for
750 ms, 8 burned out, 16 new fuel (`Usecode_TriggerLight` (6247D0)).

| Light | Radius (`Light_CreateForItem` (626780)) |
|---|---|
| Candle 0x364, 0xAFB, 0xB60; oil lamp 0x362 | 300 |
| 0xB01, 0xB61 | 350 |
| Torches 0x240, 0x35D, 0x3B7; lanterns; 0xC38 | 400 |
| Braziers 0x2ED, 0x2EE; 0x84F, 0xC47 | 500 |
| 0x5F5, 0x691, 0x693, 0x6A5 | 650 |
| 0x66D, 0x1250 | 700 |
| 0xBF6, 0xBFA, 0xBFB, 0xE36, 0xE37 | 800 |

Property 0x22 on the object replaces the radius.

---

## 6. Containers, doors and keys

**Keys.** All door and chest keys are of class 0x23D: gold, copper, iron and silver keys, Laszlo's, Bastion, Destard,
jail and inn keys. A key fits if its **link** number is the same as that of the lock. The color does not matter. You do
not use the key; it is enough to carry it when you use the door. **It is used up.** The Hythloth Key (0x1564) has a
class of its own and opens no ordinary lock; a script must ask for it **[M]**. There is a process for using a key on a
door (`UseKeyProcess::Run` (63D2E0)), which could even lock doors, but nothing starts it.

**Chests and boxes** (0x24E, 0x4C5, 0x75F, 0x760, 0xCF9), **bags** (`Usecode_UseContainer` (658060))

* Using runs the thing's script first, then opens or closes it. The lid takes 500 ms (`UseContainerProcess::Run` (6589F0)).
* Locked is flag 0x8000. Without the key you get a message.

**Crates and barrels** (0x75A, 0x75C, 0x75E, 0x216, 0x217) break at any hit of slash, blunt, thrust, 0x200 or lightning type, however weak; pure fire, cold or
magic does nothing. Fixed ones do not break. Up to seven pieces fly off (`Usecode_BreakContainer` (658BE0)).

**Doors** (`Usecode_UseDoor` (63B8E0), `Usecode_TriggerDoor` (63BD30))

* A door swings 90 degrees in 1 s. Types 0x13F0 and 0x13F1 need 3 s, 0x125C and 0x125D 4 s (table 0x7A7FA8).
* It closes by itself after **30 s**. If the Avatar stands closer than one door width, it waits 5 s more, again and again
  (`AutomaticDoorTimer::Run` (63CC30)).
* A double door is two objects of matching types within 32 units; both open, close and unlock together (`Door_FindPartner` (63B590)).
* The closed angle is kept in property 0x3D (plus 10, so that 0 means "not yet known"). A door with the fixed flag does not work.
* Orders from scripts: 0 open, 1 close, 2 change; with 0x8000 the other half as well.

**Lockpicks** do nothing: the handler is empty (`Usecode_UseLockpick` (63D880)).

**Wardrobes** (0x89A, 0x89B, 0x89D, 0x89E) open both doors by 110 degrees, 10 degrees per frame, so faster on a faster computer
(`AnimateWardrobeProcess::Run` (5E63F0)).

---

## 7. Levers, buttons, plates and other switches

A switch runs one of the numbered scripts of the object: mostly script 0 for "on" and script 1 for "off".

| Thing | What it does | Function |
|---|---|---|
| Lever 0x3FE, 0xEBD | turns 60 degrees in 300 ms; on = script 0, off = script 1. Orders: 0 on, 1 off, 2 change, + 4 run the script too | `Usecode_TriggerLever` (632B70), `LeverAnimationProcess::Run` (632940) |
| Button (8 types) | runs script 0 at once, looks pressed for 2 s, and can be pressed again in that time | `UseButtonProcess::Init` (635CC0), `UseButtonProcess::Run` (635D50) |
| Valve 0xD56 | runs script 0 and turns; can be used again when the turn is over. It has no "off" | `Usecode_UseValve` (5E8B60) |
| Floor switch 0x6A2 | script 0 at each step on it; it stays pressed for good. Flags 0x18000: 0x8000 only creatures, 0x10000 only the Avatar | `Usecode_TouchFloorSwitch` (6330F0) |
| Pressure plate 0x6BB | counts what lies on it: the first thing runs script 0, the last to leave script 1. Weight plays no part, a spoon is enough | `Usecode_PressurePlate` (5E6860) |
| Target 0x6A4, 0x6A7, 0x168E | script 0 when an arrow or fire missile hits, script 1 for the missile 0x853 | `Usecode_HitTarget` (6332B0) |
| Trigger area 0x457 | script 0 on entering, script 1 on leaving; property 0x40 gives the box and who counts | `Usecode_TouchTriggerArea` (632C40) |
| Proximity sensor 0x13F9 | script 0 inside the inner circle, 1 outside the outer one; more than 100 units of height counts as outside | `AvatarProximityProcess::Init` (636330) |
| Teleporter 0x849 | runs script 0 on touch, 1 on leaving; only the Avatar, unless flag 0x10000 is set | `Usecode_TouchTeleporter` (635ED0) |
| Force field 0x8EB | runs its scripts on touch; all fields with the same link within 1280 units light up together | `Usecode_TouchForceField` (6354A0) |
| Detector area 0x15E8 | sets story flags while something is inside: 751 the wizard eye, 752 the Avatar, 753 a teleport marker. So the maps forbid some spells | `Usecode_TouchDetectorArea` (632EF0) |
| Watcher 0x141A | see below | `MagicEyeProcess::Run` (652C30) |
| Pedestal 0x12D1 | once a second it looks for a globe (0x12D2-0x12D9) with its link within 640 units; the globe flies to it (at least 2 s), then script 1 runs with the number of the globe | `GlobePedestalProcess::Run` (637130) |
| Puzzle timer 0x446 | runs script 0 and 1 in turn after set times | `PuzzleTimerProcess::PuzzleTimerProcess` (653C50) |

**The watcher** is an eye on a wall. It sees up to 500 units far, 200 up and down, 60 degrees to each side (90 when nearer than 200) and
needs a free line. It runs script 0 when it sees you and script 1 when it loses you. It looks once a second, and five times a second
while it sees somebody. **An invisible Avatar passes**: things with property 0x20 of 0x8C or more are not seen.

---

## 8. Things that move

| Thing | What it does | Function |
|---|---|---|
| Portcullis 0x409 | 125 units up in 39 steps of 100 ms (faster with speed bits 1-2 of the order: 50, 33, 25 ms) | `AnimatePortcullisProcess::Run` (631910) |
| Sliding portcullis 0xCD4 | 180 units up, left or right, or 240 down, by flags 0x18000 | `SlidingPortcullis_Open` (632270), `SlidingPortcullis_Close` (632450) |
| Stone block 0x8AC | up or down, 4 units per 100 ms; when blocked it stops, turns back, waits 1.6 s or vanishes, as the order says | `StoneBlockProcess::Run` (633E70) |
| Lift 0x7F0 | follows a path of linked markers, 70 units a second if the order gives no speed | `LiftSupport::Init` (62AE20), `LiftSupport::Update` (62AF30) |
| Floating platform 0x7EC | bobs when empty; can sink 16 units under a rider in 750 ms | `FloatingPlatformSupport::OnRiderAdded` (629420) |
| Attractor 0x8BA | pulls or pushes creatures and light things (weight byte below 128), at most 100 at once, not nearer than 64 units | `AttracterRepellerProcess::Run` (634520) |
| Hanging things, class 0x24D | signs, herbs and training dummies swing when used, hit or in the wind | `HangingItem::Run` (5E7520) |

* What is dropped on a lift, platform or ship (up to 128 units above it) rides along (`ObjectHandle::UpdateSupport` (4C5D20)).
* Orders for lift and floating lantern are left in property 0x3D and flag 0x10000 (`Usecode_TriggerLift` (62B740),
  `Usecode_TriggerFloatingLantern` (62AB30)).

---

## 9. Breaking things, fire and traps

**Durability** (`Usecode_DefaultDamage` (623B60)). A thing has property 0x10, or if that is 0 a value of its type; 255 means it cannot be harmed. A
hit takes its damage off **only if it is smaller than what is left**. A stronger hit changes nothing. This general handler never destroys
the thing. Scripts can test the value.

| Thing | Damage | Function |
|---|---|---|
| Fire (14 types; torches only when lit) | creatures: 10 fire each second while they touch it; things: 4 once | `Usecode_TouchFire` (5EBE10), `FireDamageProcess::Run` (5EBB10) |
| Hot object 0x5D4 | 25 fire per touch | `Usecode_TouchHotObject` (659C50) |
| Fire trap 0x5DA | 3 x property 0x10, fire | `Usecode_TouchFireTrap` (659AF0) |
| Fireball object 0x569 | property 0x10, fire, then it is gone | `Usecode_TouchFireball` (659A30) |
| Fire missile 0x85B, 0x865 | property 0x10, fire | `Usecode_TouchFireMissile` (633200) |
| Spike 0xD71 | property 0x10, or 10 | `Usecode_TouchSpike` (5EB470) |
| Cobweb | falls apart in two steps, one per hit, whatever hits it | `Usecode_DamageCobweb` (5E9DA0) |

A fire 0xEAD can be put out with cold only if it has a link number (`Usecode_DamageFire` (6599D0)).

**Missile traps** (`FireMissleProcess::Run` (6569B0)) are started by scripts. They aim at a linked object within 2048 units, at the Avatar, or in a
fixed direction.

| Missile | Damage | Radius |
|---|---|---|
| Fireball 0x109C | 10-49 fire (type 0x240) | 70 |
| Arrow 0x512 | 5-19 | 70 |
| Others | by their own touch handler | - |

**Cannon** 0x264 (`Usecode_FireCannon` (5E9EA0)). It needs a cannonball (0x1075) within 512 units and uses it up. The ball flies 2000 units and explodes
with power 50 (`Cannonball_OnImpact` (5EA320)).

**Explosion** (`Explosion_Apply` (6234E0)). The radius is 4 x power, at most 480; for the cannon 200. Every creature and
every thing that is not fixed takes power x (1 - distance / radius) + 1. Things within three quarters of the radius are
pushed, light ones more, and get a second hit whose number is broken (section 14).

**Monster generator** 0xEDB (`Usecode_StartMonsterGenerator` (5E9C60), `MonsterGeneratorProcess::Run` (5E9A30)). It works once each time the
area is loaded, not by the clock. Property 0x81 is the chance in percent, 0x80 the kind, 0x82 the most of that kind within 1900 units. So
walking away and coming back can bring one more.

**Things that grow back.** An object with property 0x54 is an invisible template. When its area is loaded and nothing of the same type
lies exactly there, a new one appears (`ObjectStore::InstantiateChunk` (4C9F60)). Take it, go far away, come back, and it is there again.

---

## 10. Books, signs, maps and instruments

* **Books** and **scrolls to read** open the text with the number in property 0x4D, then run their script (`Usecode_ReadBook` (5E9500),
  `Usecode_ReadScroll` (65D160)).
* **Signs, plaques and gravestones** show it over the thing for (length / 10) + 2 seconds (`Usecode_ReadSign` (5E96F0)).
* **Maps**: 17 items open map pages 1-17: seven treasure maps, nine town and area maps, and the Charts of Britannia (`Usecode_ReadMap` (5EB4F0)).
* **Clock** 0xA2F: tells the game time, in words in the English game, as numbers in the others (`Usecode_UseClock` (654D80)).
* **Sextant** 0x584: gives the position in degrees (`Usecode_UseSextant` (6547B0)).
* **Telescope** 0xC6F: only runs its script (`Usecode_UseTelescope` (5EBFB0)).
* **Chairs** run their script and the Avatar sits down (`Usecode_UseChair` (65D0C0)).

---

## 11. Digging and other things that do nothing

**Digging.** There is a Shovel (0x387), but no handler for it, and no function was found that has to do with digging. If
a treasure can be dug up, a trigger script of the map does it. The program also has a complete scene for a found
treasure, in which the Avatar holds it up in a white light; nothing starts it (`SpecialTreasureProcess::Run` (545C00)).

**Empty or without use:** lockpick, oil flask (use only), Rune of Compassion and coverstone (639C40, 639C60), bellows, which work once and
without an animation (`Usecode_UseBellows` (655F40)), and the mortar and pestle.

---

## 12. All object properties

A property is a number (one byte) with a 32-bit value, attached to one object. They are how the map makers set things up. Only objects without
the fixed flag have them. Three fit into one 16-byte block, and blocks are chained. If a property is missing the default counts, which is 0
unless the table says something else. The names are the program's own (table 0x78ED10). Where the last column says "no reader", a search of all calls with a constant
number found none; a call with a computed number would be missed.

**General**

| No. | Name | Meaning | Where |
|---|---|---|---|
| 0x04 | Handle | link to the handle table while the object is in use | `ObjectHandle::Release` (4C3B90) |
| 0x05 | Contents | first thing inside | `GameObject::FirstChild` (4BF250) |
| 0x06 | Sound Effect | sound record of this object | `GameObject::GetSoundRecord` (4C0D30) |
| 0x07 | Candle Time | seconds of fuel left; default 20; 0xFFFF = forever | section 5 |
| 0x08, 0x09 | Portal data | doors between inner and outer spaces | `Space::ContainsBody` (53D740) |
| 0x0A | Avatar's Inventory | marks things that were taken from the Avatar and come back later | `Inventory_GiveBackMarkedItems` (440220) |
| 0x10 | Hit Points | start health of a creature; durability of a thing; damage of a trap | section 9 |
| 0x11 | Quantity | size of a stack; default 1 | `ObjectStore::ChangeQuantity` (4CE630) |
| 0x13 | Owner | can be set by scripts; no reader, so taking owned things has no result here | - |
| 0x14 | Enchantment | high half: spell; low half: charges, never counted | `ObjectHandle::GetEnchantSpell` (4C57A0) |
| 0x15 | Highway Links | no reader | - |
| 0x20 | Translucency | 0xFF = invisible, 0x100 = set by lamps and sound sources so that they are not drawn **[M]** | many |
| 0x3B | SF Trigger | trigger script | `Trigger_RunScript` (54F850) |
| 0x3C | Variable | counter for scripts; below 0x8000 it is set to 0 when the object is unloaded | `ObjectStore::DestroyInstance` (4CC800) |
| 0x3D | Misc Usecode 1 | different for each class, see below | - |
| 0x3E | OO Trigger | trigger script; also makes the thing usable | `GameObject::IsUsable` (4C19C0) |
| 0x3F | Timer | puzzle timer: bits 16-31 time in 10 ms, 4-7 share of the second part in tenths, 8-10 clock | `PuzzleTimerProcess::PuzzleTimerProcess` (653C50) |
| 0x40 | Trigger Area | bits 0-1 who counts (0 all, 1-2 the Avatar, 3 things with the same link), 2-7 unit, 8-15 width, 16-23 depth, 24-31 height, each times the unit | `ObjectStore::CreateInstance` (4CBD80), `Usecode_TouchTriggerArea` (632C40) |
| 0x41 | Misc Usecode 2 | see below | - |
| 0x42 | Scale | size in percent; default 100 | `ObjectStore::GetScaleFromProperties` (4D06A0) |
| 0x49, 0x4A, 0x4B | Scale X, Y, Z | per axis; default 100 | same |
| 0x4C | Chunk Crossing | the object reaches into neighboring map cells | `GameObject::LinkToAllCells` (4C1710) |
| 0x4D | Book Number | text of a book, scroll or sign | section 10 |
| 0x4E | Tint | color, 5 bits per channel | `ObjectSlot::CreateAppearance` (4CE7C0) |
| 0x4F | Supported Item | type and link of the lift or ship on which it stands | `ObjectHandle::UpdateSupport` (4C5D20) |
| 0x50, 0x51 | Marker Distance, Marker (x,y) | no reader | - |
| 0x53 | Hint Level | not 0: the thing flashes when it comes into view | `SightFlashList::Update` (4B6F70) |
| 0x54 | Regeneration | the thing grows back (section 9) | `ObjectStore::InstantiateChunk` (4C9F60) |
| 0x55 | Regeneration time | no reader: things do not wait before they grow back | - |
| 0x57 | Use Distance | only the value 2 does something: no hand movement. The distance is worked out and then not used | `PlayerControl::UseObject` (525740) |
| 0x58 | Non Moveable | cannot be dragged; also "in use" | `Item_CanDrag` (44CB20) |
| 0x5A | Ribbon Text Override | journal note when first taken | `InterfacePanel::SignalItemTaken` (5AEC30) |
| 0x60 | Water Area | extent of a piece of water, 4 x 8 bits | `ChunkGrid::UpdateWaterUnderObject` (52D5B0) |
| 0xFF | Next Property Pointer | the chain of blocks | - |

**Inventory**

| No. | Name | Meaning | Where |
|---|---|---|---|
| 0x70 | Exclude from Backpack | 1 = on the toolbelt | `ToolbeltGump::AddItem` (5CB870), `ToolbeltGump::CreateItems` (5CB470) |
| 0x71 | (no name) | which of two ways of casting a scroll or spell from the belt uses (section 2) | `ToolbeltGump::UseItem` (5CB950) |
| 0x74 | Exclude from Contents | worn, held or kept by the interface; not shown, not sold | `NpcRecord::Equip` (4F0530) |
| 0xA0 | Gump Screen X,Y | place of the container's window | `ContainerGump::Open` (5C95A0) |

**Light, weather and sound**

| No. | Name | Meaning | Where |
|---|---|---|---|
| 0x21, 0x22, 0x23 | Light Color, Range, Flicker | light source 0x5E6; all 0 = white, 400 | `Usecode_LightSourceAppear` (659CF0) |
| 0x52 | SunRemover Range | radius without daylight; default 1000 | `Weather::UpdateDarknessSources` (5BC9E0) |
| 0x61, 0x62 | Fog Color, Fog Range/Dist | light and fog of an area 0x1495 | `Usecode_LightAreaAppear` (5E97E0) |
| 0x90, 0x91 | Ambiance Min Range, Max Range | distances of a sound source 0x4E7 | `Usecode_SoundEmitter` (5EB340) |
| 0x92 | Ambiance Sample ID | sound number + 1 | same |
| 0x93 | Ambiance Sound ID | the running sound, set by the program | same |
| 0x94 | Ambiance Max VolPct | volume in percent; 0 = 100 | same |

**People and creatures**

| No. | Name | Meaning | Where |
|---|---|---|---|
| 0x43 | Combat AI | copied at the start; 1 or 0xFFFF: does not act **[M]** | `NpcObjectTable::InitNpc` (4F29D0) |
| 0x44 | Default Activity | what the person does when nothing else is planned | same |
| 0x45 | Notice Enemy Data | how the creature notices enemies | same |
| 0x46, 0x47 | Home Location | home; default -1 = where it stands | `NpcRecord::GetHomePosition` (4F3BB0) |
| 0x48 | Path Egg Follow Link | path to follow | `PathEggFollower::Run` (54BA10) |
| 0x56 | Npc Alive Time | two times in game minutes; low and high half. A nameless creature appears only between them, across midnight if the first is larger. Tested only when the area is loaded | `ObjectStore::CreateInstance` (4CBD80) |
| 0x59 | Npc Data is Hawkwind | uses Hawkwind's record | `GameObject::GetNpcRecord` (4BF6A0) |
| 0x72, 0x73 | Spell List1, List2 | the spells a mage knows, one bit each | `AI_Mage::InitSpells` (4DD000) |
| 0x75 | Stun Time | seconds a wyrmguard sleeps; 0 = 10 | `AI_Wyrmguard::ReadStunSettings` (5B5DB0) |
| 0x76, 0x77 | Min/Max Damage, Min/Max Defense | replaces the normal damage or defence; low half minimum, high half maximum | `NpcManager::ApplyMeleeDamage` (4F79D0), `NpcManager::ApplyNaturalDamage` (4F82F0), `NpcManager::ApplyBowDamage` (4F86B0) |
| 0x80-0x83 | Creature Type, Spawn Percent, Max Of Type, Creature Link Num | monster generator (section 9) | `MonsterGeneratorProcess::Run` (5E9A30) |

**What 0x3D and 0x41 hold, by class**

| Thing | 0x3D | 0x41 |
|---|---|---|
| Door | angle when closed, plus 10 | - |
| Pressure plate | number of things on it | - |
| Portcullis 0x409 | height when closed | - |
| Sliding portcullis | x of the closed place (y is in 0x41, z in 0x40) | y |
| Hanging thing | swing: bit 0 on, then period (0.1 s), angle, seconds until half | the same for turning (`HangingItem::Init` (5E72C0)) |
| Lift, floating lantern | the last order | - |
| Moongate | goal 1-8 | its effect |
| Circle of stones | - | effect, -1 = none (`Usecode_CircleOfStonesAppear` (6339C0)) |
| Proximity sensor | bits 0-11 inner radius, 16-27 outer radius, 0x1000 active, 0x2000 both circles in turn, 0x4000 run the script on loading | - |
| Watcher | order: who to watch, open, close | - |
| Candle of a binding circle | 1 = lighting it starts the ritual | - |
| Shamino | bits 1, 2, 4 for bell, book and candle | - |

When an object moves into the inventory of an NPC only 70 of the properties are copied (`ObjectStore::CopyFromStore` (4CD590), list
0x78EE28).

---

## 13. Items in trigger scripts

Most puzzles are not in the program but in scripts on the maps. A few commands that touch items
(`Trigger_RunScript` (54F850), `Trigger_SendToObject` (5510A0)) **[M]**: *(from the notes of this project; only the main points were read again)*

* An object is addressed by type and link, within 1280 units if the script sets no other radius.
* Commands send event 2 with an order (that is how levers move portcullises), create, destroy, hide and show objects, change type, link, flags,
  size, color and translucency.
* They can set four properties directly: Quantity, Hit Points, Owner and Hint Level, and count with Variable (0x3C).
* A test can ask how many of a type the Avatar carries. It looks only at the **first stack** found, not at the sum.

---

## 14. Known bugs

All read in the code; how often you meet them depends on the maps.

* **Levers need fewer than 100 frames a second.** The step is cut to whole degrees. From 100 to 200 frames a second a lever sticks in one direction, above 200 it does not move at all (`LeverAnimationProcess::Run` (632940)). The clock of Windows normally keeps the game below that ([UR-048](../CODE_REVIEW.md#3-limits)).
* **The second half of a double door** does not see you standing in it: the distance to the second half is measured from a value that is never
  set (`AutomaticDoorTimer::Run` (63CC30)).
* **Trap damage above 127** turns negative, because property 0x10 is cut to a signed byte. It affects fire traps (from a value of 43 on, as
  it is tripled), spikes and missiles (659AF0, 5EB470, 633200, 659A30).
* **The second hit of an explosion** has the same fault: the number is far above 127 and what arrives is practically random
  (`Explosion_Apply` (6234E0)).
* **A strong hit does not hurt a thing**, a weak one does (section 9).
* **Poisoned bread** is never used up, nor is **flour** when you *use* it. Dropped flour is.
* **Property 0x56 and creatures**: the hours are tested only when the area is loaded, so nobody vanishes before your eyes.

**Open:** where the oven step of baking is; whether chests really refuse everything; which script digs up treasure; what the values of the
Combat AI and Notice Enemy properties mean in detail.
