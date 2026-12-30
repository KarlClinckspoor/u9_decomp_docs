# Ultima IX: creature and NPC AI

How creatures and people decide what to do in Ultima IX: Ascension: whom they notice, whom they attack, when they
strike, cast, block or run. It is read from the decompiled `u9.exe` and from the shipped data. Most of it was not tried
in the running game. See [README.md](README.md) for the conventions. What a creature leaves behind and how it gets into
the world is in [loot-and-spawning.md](loot-and-spawning.md); how it finds its way in
[npc-movement.md](npc-movement.md); the spells in [spells.md](spells.md); the damage formulas in
[`EXE-RESEARCH.md`](../EXE-RESEARCH.md).

Functions are named `Class::Function` (address). Tags: **[H]** read directly at the address given; **[M]** read, but the
meaning is inferred; **[L]** a guess.

Units: 128 world units are one terrain tile. Times are real milliseconds or seconds. `random(a, b)` is a whole number
from a to b, both included. **R** is the notice range of the creature (record +0x54). "Record" is its entry in
`runtime/NPC.FLX`, "object flag" a bit in the flags of the placed object (+0x14). "Row" is a line of the table of natural
attacks (section 6).

Contents
1. [The short version](#1-the-short-version)
2. [The AI object](#2-the-ai-object)
3. [All 64 kinds](#3-all-64-kinds)
4. [Classes and slots](#4-classes-and-slots)
5. [Rules all creatures share](#5-rules-all-creatures-share)
6. [Natural attacks](#6-natural-attacks)
7. [People and other weapon users](#7-people-and-other-weapon-users)
8. [Beasts](#8-beasts)
9. [Undead, demons and magical creatures](#9-undead-demons-and-magical-creatures)
10. [Gargoyles, dragons and Zhah](#10-gargoyles-dragons-and-zhah)
11. [Water, ships and harmless animals](#11-water-ships-and-harmless-animals)
12. [Data or code](#12-data-or-code)

---

## 1. The short version

* A creature that is marked aggressive looks for enemies inside its notice range. It needs a clear line of sight. Most
  have eyes all round. **[H]**
* It takes the nearest enemy, but strongly prefers whoever is already fighting it.
* Everybody else fights only when attacked. Then the victim may call friends, from up to four notice ranges away.
* Monsters do not fight each other by default. Different link numbers on the placed objects make them enemies.
* Each kind of creature has its own small program. Some have a trick to find:

| creature | the trick |
|---|---|
| Crusty | thrown on its back it takes ten times the damage |
| Demon | cannot be hurt while its helper lives: kill the helper first |
| Slasher Demon | a cloud protects it against weapons; fire, cold and lightning break the cloud |
| Liche | invisible most of the time; a hit makes it appear |
| Zombie | falls into two new enemies |
| Skeleton | comes back after 15 to 30 s unless you take a bone away |
| Vampire bat | keeps away from light until it is hit for the first time |
| Vulture | prefers entrails on the ground to living prey |
| Wyrmguard | some can be shut down; it gets up only while you do not look |
| Goblin captain | retreats below 15 % health |
| Creeper plant | its spit can grow a new plant |

---

## 2. The AI object

* Each creature or person that is alive in the loaded part of the world has one **AI object**, made by
  `NpcManager::CreateAI` (4F5DC0). The manager keeps a list of them and an index by record number. **[H]**
* **Kind -1 gets no AI object** (58 records: quest givers, shrines, scenery people). They never act by themselves. **[H]**
* `NpcManager::Update` (4F72F0) runs once per frame. For each AI object it counts the sight counter down, applies poison
  and calls the brain, which is `Update` (slot 0x150) of the class. The brain runs only when
  * the creature is alive (or its class says that it still has something to do after death: `UpdatesWhenDead`, slot 0x120),
  * it is in a fight or `NoticeEnemies` has just found somebody,
  * it is near enough to the Avatar; the limit is the view distance of the camera (`AI_Base::UpdateInRange` (43E8D0); in
    a film scene always),
  * it is not frozen, and bit 0x80 at record +0xC4 is clear. **[H]**
* That last bit comes from **property 0x43 "Combat AI"** of the placed object. The values 1 and 0xFFFF set it in
  `NpcObjectTable::InitNpc` (4F29D0). Such an NPC takes no part in fights: its brain does not run and nobody can choose it
  as a target. The shipped maps have it on nine objects, five of them with 0xFFFF. **[H]**
* Without a fight the **activity system** decides what an NPC does: walking, sleeping, forging and so on. A fight
  replaces the activity (`ActivityManager::SetCombatOverride`, 4041B0) and gives it back at the end
  (`ActivityManager::ClearCombatOverride`, 4041E0). A few classes add idle behaviour of their own (slots 0x164 to 0x16C). **[H]**

---

## 3. All 64 kinds

The kind is the number at record +0x44. `NpcManager::CreateAI` (4F5DC0) picks the class. The address is the constructor;
where the code builds the object on the spot, the address of the table of virtual functions (vtable) is given with a "v".
Kinds 16, 18, 35, 37 and everything above 63 get plain `AI_Base`, which notices enemies but has no attack. **[H]**

| kind | class | address | creatures (record numbers) |
|---|---|---|---|
| -1 | none | - | 58 records |
| 0 | `AI_Avatar` | 416300 | the Avatar 0; also 32, 154, 197, 199, 294, 314 |
| 1 | `AI_GiantBat` | 4A7570 | Giant Bat 193 |
| 2 | `AI_VampireBat` | 5B2B60 | Vampire Bat 35 |
| 3 | `AI_Vulture` | 5B4380 | Vulture 187 |
| 4 | `AI_Crusty` | v 74AE08 | Crusty 142 |
| 5 | `AI_Demon` | 447EF0 | Demon 184, Stone Demon 134, Bloated Demon 33, Demon Triumvirate 107, 282 |
| 6 | `AI_SlasherDemon` | 528800 | Slasher Demon 130 |
| 7 | `AI_Dragon` | 4501E0 | dragons 110, 149, 212, 247, 299, 326 |
| 8 | `AI_Zombie` | 5C10F0 | Zombie 206 |
| 9 | `AI_GargoyleDrone` | 4A1460 | drones 137, 173, 213, 220, 330 |
| 10 | `AI_WingedGargoyle` | v 7462B0 | 5, 10, Winged Gargoyle 16, Terfin Winged Gargoyle 56, Gargoyle Guard 61, 172, 190 |
| 11 | `AI_Zhah` | v 745F38 | Zhah 217; also 255 |
| 12 | `AI_Gazer` | 4A47A0 | Gazer 202, 191 |
| 13 | `AI_Spirit` | 4A6C20 | spirit 210 |
| 14 | `AI_GoblinGrunt` | v 74A940 | Goblin Grunt 192, 267 |
| 15 | `AI_GoblinCaptain` | 4AC910 | Goblin Captain 34, 272 |
| 16 | `AI_Base` | 43BFF0 | none |
| 17 | `AI_ChestMimic` | 436A80 | Chest Mimic 186 |
| 18 | `AI_Base` | 43BFF0 | none |
| 19 | `AI_CreeperPlant` | v 74AB10 | Creeper Plant 45 |
| 20 | `AI_GiantRat` | 4A76C0 | Giant Rat 194 |
| 21 | `AI_SmallRat` | 52DB90 | Small Rat 28 |
| 22 | `AI_Skeleton` | 525FD0 | Skeleton 203, 262, 263, 287, 306 |
| 23 | `AI_Spider` | 4A8590 | Giant Spider 242 |
| 24 | `AI_PhaseSpider` | 506550 | Phase Spider 195 |
| 25, 26 | `AI_Wolf` | v 74A7A0 | Wolf 198, Arctic Wolf 152 |
| 27 | `AI_Hellhound` | v 74A458 | Hellhound 47 |
| 28 | `AI_Songbird` | 532320 | birds 183, 219, 327, 328, 329, 338 |
| 29 | `AI_Butterfly` | 430600 | butterflies 86, 87, 103, 108 |
| 30 | `AI_Dog` | v 74A2A8 | Dog 304 |
| 31 | `AI_SmallFish` | 52D6F0 | Small Fish 37 |
| 32 | `AI_PredatoryFish` | 5169A0 | Predatory Fish 209 |
| 33, 43 | `AI_Goat` | 5C06D0 | Goat 293, Pig 298 |
| 34 | `AI_Peasant` | 4EFF00 | 54 peasants |
| 35 | `AI_Base` | 43BFF0 | none |
| 36 | `AI_Pirate` | 506B40 | 12 pirates and bandits |
| 37 | `AI_Base` | 43BFF0 | Bandit 296 |
| 38 | `AI_Archer` | 51C420 | 55, Generic Robinhood 50, Skeleton Archer 196, 231 |
| 39 | `AI_Mage` | 4DCEA0 | 28 mages, among them Generic Mage 76 and Goblin Commander 17 |
| 40 | `AI_Ninja` | 4EF770 | 10 staff fighters |
| 41 | `AI_Brute` | 42F480 | Brute 207, 269, 346 |
| 42 | `AI_Guard` | 4ADB30 | 10 guards |
| 44 | `AI_IceHound` | v 74A600 | Ice Hound 46 |
| 45 | `AI_SeaMonster` | 5222E0 | Sea Monster 155 |
| 46 | `AI_Liche` | 4D4650 | Liche 300, Khelereth 305 |
| 47 | `AI_Leggy` | 5C1DB0 | Leggy 204 (legs of a zombie) |
| 48 | `AI_Torsoid` | 5C2930 | Torsoid 205 (upper half of a zombie) |
| 49 | `AI_Commoner` | 545220 | 65 townsmen, miners, thugs |
| 50 | `AI_Kind50` | 41E730 | none among the 352 records |
| 51 | `AI_Fishschool` | 491C60 | Fishschool 106 |
| 52 | `AI_SmallSpider` | 52EFB0 | Small Spider 158 |
| 53 | `AI_PirateShip` | v 74AC90 | Pirate Ship 208 |
| 54 | `AI_NpcShip` | v 745990 | NPC Ship 185 |
| 55 | `AI_MagicDart` | 4DE170 | Magic Dart 97 |
| 56 | `AI_Guardian` | 4AE360 | the Guardian 160 |
| 57 | `AI_WrongGuard` | 549910 | Generic Wrong Guard 74 |
| 58 | `AI_Dragonfly` | v 74A138 | Dragonfly 297 |
| 59 | `AI_Swan` | v 749FC8 | Swan 144 |
| 60 | `AI_Chicken` | v 749E58 | Chicken 145 |
| 61 | `AI_Ghost` | 4A72E0 | ghosts, among them Salvador 89 |
| 62 | `AI_Wyrmguard` | 5B5AF0 | wyrmguards, special guards, Dupre 243 |
| 63 | `AI_UnusedCommoner` | 5B6080 | no record uses it |

---

## 4. Classes and slots

```
AI_Base (92 slots)
 |-- AI_Chicken, AI_Dragonfly, AI_Goat, AI_Kind50, AI_SmallRat, AI_Swan, AI_NpcShip, AI_PirateShip,
 |   AI_ChestMimic, AI_CreeperPlant, AI_Crusty, AI_Demon, AI_Gazer, AI_GiantRat, AI_Liche, AI_MagicDart,
 |   AI_Spirit, AI_WingedGargoyle, AI_Zhah, AI_Zombie, AI_Leggy, AI_Torsoid
 |-- AI_Wolf: AI_Dog, AI_Hellhound, AI_IceHound
 |-- AI_Spider: AI_PhaseSpider, AI_SmallSpider
 |-- AI_Fish: AI_SmallFish, AI_PredatoryFish, AI_Fishschool, AI_SeaMonster
 |-- AI_Flying: AI_GiantBat (AI_VampireBat), AI_Vulture, AI_Songbird, AI_Butterfly, AI_Dragon, AI_SlasherDemon
 |-- AI_Humanoid (116 slots): AI_Avatar, AI_Brute, AI_GoblinGrunt, AI_GoblinCaptain, AI_Pirate, AI_Skeleton
       |-- AI_Commoner: AI_UnusedCommoner
       |-- AI_Ninja: AI_GargoyleDrone
       |-- AI_Archer: AI_Peasant
       |-- AI_Guard: AI_Ghost, AI_WrongGuard, AI_Wyrmguard
       |-- AI_Mage: AI_Guardian
```

A **slot** is the byte offset of a virtual function in the vtable. A class changes a behaviour by putting its own
function there. The address is the version of the class in the heading. **[H]**

### AI_Base

| slot | function | what it does |
|---|---|---|
| 004 | `StartAttack` 43DC80 | begins an attack; empties the list of creatures this attack has already hit, so each is hit once |
| 008, 014 | `StartBlock` 43DC90, `StartDodge` 43DCF0 | nothing in the base |
| 00C, 010 | `Stun` 43DCA0, `EndStun` 43DCD0 | stun for some time, end of it |
| 018, 01C | `BlocksNaturalAttack` 43DD30, `BlocksWeaponAttack` 43DD00 | does it block this hit? |
| 020 | `OnDeath` 43F0F0 | death (section 5) |
| 028, 02C | `OnHit` 43F410, `OnBlockedHit` 43F660 | it was hit; it blocked a hit |
| 030 | `OnIncomingAttack` 43F670 | somebody starts an attack on it |
| 038, 03C | `OnHitLanded` 43F690, `OnAttackBlocked` 43F810 | its own attack hit; was blocked |
| 040 | `OnNpcDied` 43F970 | somebody else died |
| 048 | `OnUsed` | the player used (touched) it |
| 04C | `SpawnHitSpark` 43F840 | the spark of a hit |
| 060 | `OnKill` 43FA00 | it killed somebody |
| 064 | `WanderStep` 43EC70 | one step of wandering |
| 068, 06C | `SpawnDeathDebris` 43D700, `SpawnDeathBlood` 43DA90 | skull, entrails, blood |
| 070, 074 | `FaceNpc` 43DD60, `IsFacingNpc` 43DDB0 | turn to somebody; is it facing them within an angle? |
| 07C, 080, 084 | `GetHeadingToNpc` 43DEE0, `GetHeadingFromNpc` 43DF60, `GetDistanceToNpc` 43DFE0 | directions and distance (99999 if there is no such NPC) |
| 088 | `CanSeeNpc` 43E0C0 | sight test |
| 08C | `IsFriendly` 43E200 | friend or enemy |
| 090 | `GetRadius` 43E4C0 | body radius |
| 094 to 0AC | `IsAttacking`, `IsBlocking`, `IsMoving`, `IsPathfinding`, `IsIdle`, `IsPathBlocked`, `IsStunned` | questions about the present action |
| 0B0, 0B4, 0B8 | `OnAnimEvent` 43CB80, `OnAnimLoop` 43CB90, `OnAnimEnd` 43CBA0 | messages of the animation; the moment of a hit comes through 0B0 |
| 0BC, 0C0, 0C4 | `OnPathFinished` 43CBB0, `OnMoveEnded` 43CC00, `OnMoveObstructed` 43CC10 | messages of the movement |
| 0C8, 0CC | `OnSpellFinished` 43CC20, `OnEffectEvent` 43CC90 | messages of spells and effects |
| 0D0, 0D4, 0D8 | `MoveToPoint` 43D400, `MoveToNpc` 43D220, `ShouldKeepApproaching` 43D210 | walking with a path |
| 0DC, 0E0, 0E4 | `Save`, `Load`, `Init` 43CB00 | saved game, start |
| 0EC, 0F0 | `StartCombat` 43E9F0, `EndCombat` 43EA40 | begin and end of a fight |
| 0F4, 0F8, 0FC | `GetTargetPosition` 43FB30, `IsTargetWithin`, `IsNearHome` | target and home |
| 100 | `RemoveCandidate` 43D0B0 | takes somebody off the candidate list |
| 104 | `SpawnBloodSpray` 43E690 | blood |
| 114, 11C, 120 | `UpdateInRange` 43E8D0, `CanAct` 43CC50, `UpdatesWhenDead` 416B10 | may the brain run? `CanAct` is false when dead, held or stunned |
| 124 | `CanAttack` 416B20 | returns 1; a class can say no |
| 128, 12C | `SelectTarget` 43CF30, `GetBestCandidate` 43CEF0 | choice of the target |
| 134, 138 | `ClearEnemyLists` 43CC30, `SuspendCombat` 43EFD0 | forget enemies; end the fight and notice nobody any more (used by the Fog spell through `NpcManager::MakeAllLeaveCombat` (4F9AE0), see [spells.md](spells.md)) |
| 13C, 140 | `BuildCandidateList` 43CD30, `WeightCandidates` 43CE60 | who is in range or has attacked it, who counts most |
| 144, 14C | `ExpireAttachments` 43E9A0, `AddTimedAttachment` 43E870 | things that hang on the creature for a while |
| 148, 150 | `NoticeEnemies` 43EAB0, `Update` 43CCA0 | notice test, brain |
| 154, 15C | `IsTouchedBySphere`, `IsTouchingNpc` 43D5D0 | contact tests |
| 160 | `AcceptsTarget` 416BA0 | would let a class refuse a target, but no class uses it |
| 164, 168, 16C | `StartIdleAction` 416BB0, `UpdateIdleAction` 416BC0, `IsIdleActionDone` | behaviour without a fight |

### AI_Humanoid adds or replaces

| slot | function | what it does |
|---|---|---|
| 170 | `EquipWeapon` 4BA080 | takes a weapon in hand |
| 174, 178 | `IsDrawingWeapon` 4BA630, `IsSheathingWeapon` 4BA640 | |
| 17C, 180 | `PlayAttackVoice` 4B9000, `PlayWeaponSound` 4B9010 | |
| 184 | `ArmSelf` 4B7F60 | empty; each class gives itself weapons here |
| 188 | `FindCarriedWeaponOfClass` 4B7F70 | first carried weapon of a class |
| 18C | `LoadWeaponTrailParams` 4BB760 | look of the ribbon behind the weapon |
| 190, 194, 198 | `TakeArrowFromQuiver` 4B8110, `ReturnArrowToQuiver` 4B82B0, `TakeArrowFromInventory` 4B8370 | arrows |
| 19C, 1A0 | `DrawWeapon` 4B8720, `SheatheWeapon` 4B8840 | |
| 1A4 | `StopBlock` 4B8B60 | |
| 1A8, 1AC | `KnockDown` 4B8B90, `StartGetUp` 4B8F70 | |
| 1B0, 1B4, 1B8 | `IsBusy` 4BA510, `IsWeaponDrawn` 4BA680, `IsReadyToAttack` 4BA740 | |
| 1BC | `ShootArrow` 4B9520 | looses the arrow of a bow |
| 1C0 to 1CC | `StartWeaponTrail` 4B91C0, `StopWeaponTrail` 4B9330, `StartBloodTrail` 4B9370, `StopBloodTrail` 4B94E0 | |
| 0B0 | `OnAnimEvent` 4BAD10 | at the hit moment: weapon blow, arrow, or fist, foot and head |

### AI_Flying, AI_Fish, AI_Wolf

| slot | `AI_Flying` | `AI_Fish` | `AI_Wolf` |
|---|---|---|---|
| 004 | `StartAttack` 493260 | `StartAttack` 540970 | `StartAttack` 5BF570 |
| 150 | `Update` 492350 | `Update` 540020 | `Update` 5BEEF0 |
| 170 | `InitOnFirstUpdate` 492310 | `InitOnFirstUpdate` 53FFF0 | `ChooseState` 5BF9F0 |
| 174 | `FlyAround` 492830 | `Swim` 5402C0 | - |
| 178 | `ChangeCourse` 492A80 | `RiseToSurface` 5404E0 | `ApproachTarget` 5BF760 |
| 17C | `FindLandingSpot` 492CE0 | `Dive` 540650 | `Wander` 5BF1B0 |
| 180 | `FlyToLandingSpot` 492DF0 | `ChangeCourse` 5407E0 | `NoticeTarget` 5BF190 |
| 184 | `UpdateLanded` 493250 | `SwimAway` 540CF0 | `Howl` 5BF290 |
| 18C | `FinishFallingDeath` 4939B0 | `DieWithBlood` 540EF0 | - |
| 190 | `FinishDeath` 493AD0 | `Die` 541020 | - |
| 194 | `ChooseState` 493B90 | `ChooseState` 5410E0 | - |
| 198 | `SetState` 493BD0 | `SetState` 541120 | - |
| 19C | - | `PlayAnimation` 541140 | `GetTurnAnimation` 5C0280 |
| 1A0 | `PlayAnimation` 493D90 | - | - |

---

## 5. Rules all creatures share

### Notice

* Only creatures whose record has the flag 0x8000000 at +0x48 (**aggressive**) look for enemies. `NpcManager::CreateAI`
  (4F5DC0) turns this into the working flag 0x4000000, and `AI_Base::NoticeEnemies` (43EAB0) stops at once without it. A
  creature that was attacked needs no test: it fights. **[H]**
* The **notice range R** (record +0x54) is measured on the ground, so height does not matter. **[H]**

| R | creatures |
|---|---|
| 2500 | Sea Monster |
| 2000 | Pirate Ship, Guardian |
| 1500, 1000, 400 | the three brutes |
| 0 to 1800 | dragons |
| 1200 | Giant Spider |
| 1000 | Demon, Slasher Demon, gazers, Liche, Vampire Bat, Vulture, Phase Spider, Hellhound, Goblin Captain |
| 800 | wolves, Ice Hound, Giant Rat, Goblin Grunt, Zombie, Torsoid |
| 700 | Dog, spirit, Small Spider |
| 600 | Giant Bat, Crusty, Magic Dart; archers 600 or 1300 |
| 400 to 500 | Creeper Plant, Predatory Fish, Stone Demon, Chest Mimic |
| 300 | Leggy, Wrong Guard |
| 0 | most townspeople |

* **Field of view** (record +0x56, degrees): 0 means all round, and nearly every record has 0. **Close zone** (record
  +0x57, percent of R): inside it the field of view does not matter. **[H]**
* The test goes through the enemies in range and takes the first that may be a target. If the creature **cannot see**
  that one, the test ends for this frame, even if another enemy stands in plain view. The sight test runs every fifth
  frame. **[H]** `AI_Base::NoticeEnemies` (43EAB0)
* **Sight** is a ray between the bodies. It fails for an invisible target (record flag 0x200). An object without flag 2
  (solid) sees everything. **[H]** `AI_Base::CanSeeNpc` (43E0C0)
* While the player has a container window open, the Avatar is not *newly* noticed. **[M]** same function, with
  `WorldGump::HasOpenContainer` (498630)
* Properties 0x45 (range and field of view) and 0x10 (health) of a placed object replace the values of the record.
  Health cannot be set above the maximum in the record. **[H]** `NpcObjectTable::InitNpc` (4F29D0)

### Friend or enemy

`AI_Base::IsFriendly` (43E200) decides, in this order. **[H]**

1. Itself and any NPC ship: friend.
2. If it is **charmed**: friend of its leader and of the leader's friends, nobody else. Charmed without a leader: friend of
   all.
3. Record +0xC4 bit 0x2000 ("friendly to the Avatar", 99 records): the Avatar is a friend.
4. Whoever has attacked it: enemy.
5. Same side: friend. The side is the **link number** of the placed object, or, when that is 0, the creature number.
6. Otherwise, if its own object flag 0x100 is clear: the Avatar is an enemy; others are friends if their link number is 0
   and enemies if not. The Avatar for its part counts every aggressive creature as an enemy.
7. If its own object flag 0x100 is set: friends are only others with that flag and four guard types (302 generic, 61
   gargoyle, 81 Minoc, 74 wrong guard). All others are enemies.

So monsters without link numbers leave each other in peace, because of rule 6. **To make two of them fight**, give the
placed objects different link numbers that no script uses. **[M]** This was not tried. Or patch the program: at 43E4AB
(file offset 0x3D8AB) change the bytes `75 05` to `EB 05`. Then all creatures of different types are enemies,
townspeople included. **[M]**

**Charm** (`NpcManager::CharmNpc` (4F99E0), `NpcManager::EndCharm` (4F9A50)) changes the side until it ends. Then the
charmer is an enemy again. The Guardian (160) is immune. **[H]**

### Choice of the target

`AI_Base::SelectTarget` (43CF30) runs again and again during a fight. **[H]**

* Everybody in range who is not a friend gets a score, the distance. Those who have attacked it count at any distance. The dead do
  not count. `AI_Base::BuildCandidateList` (43CD30)
* The score is multiplied by 0.5 for those who have attacked it, by 0.075 for those who have chosen it as their target,
  and by 0.5 for the present target. The lowest score wins. In practice a creature stays with whoever fights it.
* A creature that is not aggressive accepts only targets from these two lists.
* Slot 0x160 would let a class refuse a target, but no class uses it.
* No sight test here. A creature that has started keeps its target behind a wall; many classes test sight before a blow.
* Nobody left in range and no attacker left: the fight ends. There is no general timer for giving up.

### Calling for help

`NpcManager::CallForHelp` (4FACF0) runs at the start of a fight and at each hit. **[H]**

* It reaches friends within **4 x R** (4000 units if R is 0).
* Friends are those with the same link number, or, if both have none, the same creature or the same kind.
* A victim with the citizen flag (record +0xC4 bit 0x800) also calls all guards (kinds 35, 42, 57, 62).
* Other peaceful victims do not call. (The code also has a list of thirteen harmless types that never call and one of
  four that call half of the time. The lists compare creature numbers, but a nameless copy holds the number of its
  record slot there, and the citizen flag is needed anyway, so they have practically no effect **[M]**.)

### Being hit

* After a hit the creature cannot be hurt for the time at record +0xAC. 320 of the 352 records have 0.
  29 have one second: the Avatar, bats, spiders, the vulture, the Goblin Grunt, some demons and others. The Liche has 0.5 s, the Blue Dragon 0.2 s. **[H]**
  `AI_Base::OnHit` (43F410)
* Three to five spurts of blood; half of the time a stain on the ground. **[H]** same function
* One attack hits each creature only once, but it can hit several. **[H]** `AI_Base::StartAttack` (43DC80)
* **Lothar** (306) takes nothing from claws and teeth. **[H]** `NpcManager::NaturalAttackHit` (4FA110)

### Death

`AI_Base::OnDeath` (43F0F0) sets the "dead" flag (record +0x48 bit 0x20), drops what the creature carries and then calls the
loot table. See [loot-and-spawning.md](loot-and-spawning.md). Every other AI object is told about the death
(slot 0x040); only the vulture does something with it. **[H]** `NpcManager::ApplyNaturalDamage` (4F82F0) and the other
damage functions

### Wandering

`AI_Base::WanderStep` (43EC70): turn 25 to 50 degrees left or right and walk a random length that the class gives. One step
in nine starts a curve of four steps of 45 degrees. If the creature is five times in a row more than two body radii away
from where it wanted to be, it turns round (130 to 180 degrees). **[H]**

### Fleeing

There is no morale in the shared code. Single classes have it: the goblin captain retreats, peasants and small animals run,
archers and pirates keep their distance. **[H]** (sections 7, 8 and 11)

---

## 6. Natural attacks

Creatures without weapons use a table of 28 rows at data address 785738. At the hit moment of the animation
`NpcManager::NaturalAttackHit` (4FA110) puts a ball at the tip of a body part and hurts every enemy inside. The base
damage is random between the two values; property 0x76 of the placed object replaces it. **[H]**

| row | damage | who | extra |
|---|---|---|---|
| 0, 1, 2 | by Strength | people without a weapon: fist, foot, head | |
| 4 | 1-5 | dog; default of fish and flyers | |
| 5 | 8-15 | giant rat | poison |
| 6 | 25-30 | wolf, vulture | |
| 7 | 40-50 | zombie, Leggy, Torsoid | poison |
| 9 | 20-25 | predatory fish | |
| 10, 11 | 25-30 | Crusty, left and right claw | |
| 12 | 20-40 | giant spider, phase spider | poison |
| 13 | 1-8 | kick of a staff fighter | push back |
| 14 | 60-65 | creeper plant | |
| 15 | 70-80 | gazer | |
| 16 | 30-40 | magic dart | |
| 17 | 5-10 | spirit | takes mana, not health |
| 19 | 35-45 | chest mimic | |
| 20 | 75-85 | demon | |
| 21 | 15-20 | goblin grunt | |
| 22 | 70-80 | hellhound (fire) | |
| 23 | 65-75 | ice hound (cold) | |
| 24 | 5-10 | small spider | poison |
| 25 | 60-70 | none (set for the phase spider, then overwritten) | poison |
| 26 | 20-25 | giant bat | |
| 27 | 40-50 | vampire bat | poison |

* Rows 3, 8, 18 and 25 have no user that was found. **[M]**
* **Poison**: besides the damage the victim gets a stored amount, random between 0 and that damage. It loses one point every
  8 seconds until the store is empty. **[H]** `NpcManager::ApplyNaturalDamage` (4F82F0), `NpcManager::ApplyPoison` (4F9850)
* On map 14, where a new game starts, natural attacks do not hurt the Avatar. **[H]** same function
* Creatures that throw or breathe use an area damage instead (`Damage_Area`, 623050). Its numbers are fixed in the code;
  property 0x76 does not change them. **[H]**

| attack | damage | radius | type bits |
|---|---|---|---|
| dragon fire | 35-55 | 70 | 0x240 (fire) |
| sea monster spit | 20-35 | 50 | 0x280 (cold) |
| creeper plant spit | 30-40 | 30 | 8 |
| gazer bolts | 15-25 | 50 | 0x210, 0x220, 0x240 or 0x280 |
| winged gargoyle | 10-20 | 50 | 0x210 |
| Zhah's egg | 10-15 | 70 | 0x20 |

---

## 7. People and other weapon users

### What they share (`AI_Humanoid`)

* **Weapon**: the first carried one of the right class. Without one, the class makes a standard weapon out of nothing.
  Commoners, mages and the Guardian never arm themselves. **[H]**
* **Attack modes** 0, 1 and 2 are different swings with different damage. Most fighters use mode 0 in half of the
  attacks, 1 and 2 in a quarter each. **[H]**
* **Shield**: while the fighter is blocking, a blow from the front is stopped with the mean shield value in percent
  (`AI_Humanoid::BlocksWeaponAttack`, 4B8CF0). Because of a fault in the test for "front" this almost never happens, and
  a staff fighter without a shield never stops a blow: see [combat.md](combat.md#5-blocking). **[H]**
* **Reaction to a hit** (`AI_Humanoid::OnHit`, 4BA7C0): a normal hit makes them flinch. Once the Avatar has hit them in
  the current fight, they flinch only half of the time, unless the hit is critical. Special hits knock down (1 s), push
  back two body radii, or stun (3 s). **[H]**

| fighter | standard weapon | pause between attacks | ranged |
|---|---|---|---|
| Commoner | none: bare hands | 1-4 s | no |
| Pirate | scimitar | 1-4 s | no |
| Guard, ghost | longsword, kite shield | none | no |
| Wyrmguard | broadsword, shield | 1-3 s | no |
| Skeleton | broadsword, buckler | none | no |
| Ninja | staff | 0.25-3 s | no |
| Gargoyle drone | gargoyle staff | 0.5-3 s | no |
| Goblin captain | battleaxe | 1-2.5 s | no |
| Brute | spiked club | 4-7 s | no |
| Archer | bow | 1-5 s, longer when far | yes |
| Mage | none: bare hands | 2-4 s between spells | spells |

### Peasants (kind 34) and commoners (kind 49)

* A **peasant** never strikes. With an enemy within 500 units it runs away as an archer steps back (below); once its way is
  blocked it only turns to the enemy. **[H]** `AI_Peasant::FightStep` (4EFFC0)
* A **commoner** fights when attacked: turns within 5 degrees, comes near, strikes, waits 1 to 4 s. **[H]**
  `AI_Commoner::FightStep` (5453D0), `AI_Commoner::StartAttack` (545490)

### Pirates and bandits (kind 36)

Every 2 to 4 s a new choice: in 41 % of cases keep a distance of 150 to 250 units, else advance. In a quarter of the attacks
the last swing is repeated. **[H]** `AI_Pirate::ChooseTactic` (506EC0), `AI_Pirate::KeepDistance` (506F10),
`AI_Pirate::StartAttack` (506DC0). Bandit 296 has kind 37 and so only `AI_Base`: it notices but cannot strike. **[M]**

### Guards (kind 42), ghosts (61), wrong guards (57)

* A guard runs when the target is more than 500 units away. There is no pause between blows. **[H]** `AI_Guard::Update` (4ADCB0)
* When somebody attacks a guard who stands ready, he answers with a blow in about 30 % of cases and blocks otherwise.
  During his own attack he breaks off to block in about 70 %. A block lasts 0.7 to 2 s, then he strikes. **[H]**
  `AI_Guard::OnIncomingAttack` (4ADE10), `AI_Guard::StartBlock` (4ADEC0)
* A **ghost** fights like a guard, sheds no blood and is gone soon after death. **[H]** `AI_Ghost::Init` (4A7330)
* The **wrong guard** (the city of Wrong) runs script event 1 of his object when he notices the Avatar. When he reaches
  the Avatar he runs event 0 instead of a blow; that is the arrest. Against others he fights as a guard. **[H]** for the
  events, **[M]** for "arrest". `AI_WrongGuard::Update` (549960), `AI_WrongGuard::FightStep` (549AD0)

### Wyrmguards (kind 62)

* A guard with a pause of 1 to 3 s. **[H]** `AI_Wyrmguard::AI_Wyrmguard` (5B5AF0)
* With object flag 0x4000 he can be **shut down** by a hit with special effect 11. He falls and lies for the seconds in
  property 0x75, or 10 s. After that he gets up **only while he is not in the picture**: keep looking at him and he stays
  down. **[H]** `AI_Wyrmguard::OnHit` (5B5CF0), `AI_Wyrmguard::ReadStunSettings` (5B5DB0), `AI_Wyrmguard::TryGetUp` (5B5CA0)

### Ninjas (kind 40)

When attacked within reach they block in half of the cases, for 0.7 to 1.3 s. After a block they strike at once in 30 % of
cases, else wait 0.25 to 3 s. Against a stunned target they use mode 1, the kick. **[H]** `AI_Ninja::OnIncomingAttack` (4EFC50),
`AI_Ninja::StopBlock` (4EFDC0), `AI_Ninja::ChooseAttackMode` (4EFE40)

### Archers (kind 38)

* Arrows never run out: each shot makes a new one. **[H]** `AI_Archer::StartAttack` (51CA30)
* Pause: 1 s plus 4 s x distance / range of the bow. Near enemies are shot at more often. **[H]** same function
* Nearer than 500 units the archer steps back 256 to 640 units. The direction gets wilder with each failed try, and the
  distance shorter (divided by the number of failed tries plus one). Object flag 0x4000 means "hold the position": no
  stepping back. **[H]** `AI_Archer::FightStep` (51C930), `AI_Archer::Retreat` (51CBC0)
* Like every fighter with weapons an archer attacks only when it sees the target; this is tested every fifth frame. Object flag 0x8000
  adds a second test of the free line right before the shot. **[H]** `AI_Humanoid::IsReadyToAttack` (4BA740), `AI_Archer::IsReadyToAttack` (51CB40)

### Mages (kind 39) and the Guardian (56)

* Properties 0x72 and 0x73 of the placed object hold the known spells, one bit each. **[H]** `AI_Mage::InitSpells` (4DD000)
* The choice (`AI_Mage::ChooseSpell`, 4DD940) rates four groups: attack (better from far), control (better from near), healing
  (better the lower the health, but no healing spell is ever cast, because spells are compared by their damage) and movement (only when the enemy is nearer than half of R; full weight nearer than an
  eighth). Details in [spells.md](spells.md). **[H]**
* A movement spell takes the mage to a point 66 to 80 % of R from the enemy, 45 to 135 degrees to one side. **[H]**
  `AI_Mage::ChooseTeleportPoint` (4DD800)
* **A hit breaks the spell off** and starts the pause of 2 to 4 s again. So striking fast keeps a mage silent. **[H]**
  `AI_Mage::OnHit` (4DD3D0)
* Mages pay with their mana. Without enough of it they fight with bare hands. **[H]** `AI_Mage::FightStep` (4DD2F0)
* The **Guardian** is a mage whose spells against the Avatar are aimed at a random point up to 192 units off in both x
  and y, unless his object has flag 0x4000. **[H]** `AI_Guardian::CastSpell` (4AE3B0). Every hit of the Avatar on the
  Guardian comes back to the Avatar as damage, but never takes the last hit point. **[H]**
  `NpcManager::ApplyNaturalDamage` (4F82F0)

### Brutes (kind 41)

* One attack only, every 4 to 7 s. **Each blow that lands knocks the victim down.** **[H]** `AI_Brute::StartAttack` (42F680),
  `AI_Brute::OnHitLanded` (42F8C0)
* After one in three blows that land it threatens. Its steps shake the picture, less with distance. **[H]** `AI_Brute::OnHitLanded` (42F8C0),
  `AI_Brute::Threaten` (42FA20)

### Goblins

* **Grunt** (kind 14): strikes within 70 units, up to five times in a row, one blow every 1 to 1.2 s. Each further blow has a chance of two in three.
  If the second blow does not come it circles, later it steps back. Between attacks it circles, taunts and charges. **[H]** `AI_GoblinGrunt::Update` (4ABBD0),
  `AI_GoblinGrunt::ChooseState` (4AC060)
* **Captain** (kind 15), the only fighter with morale. `AI_GoblinCaptain::TacticalMove` (4ACEE0), `AI_GoblinCaptain::GetHealthLevel` (4ACF20) **[H]**

| health | behaviour |
|---|---|
| 50 % and more | advances and attacks |
| 15 to 50 % | holds its place, attacks in about 60 % of its turns |
| below 15 % | walks back; attacks only when the target looks away |

### Skeletons (kind 22)

* Blocks about a quarter of the attacks, for 0.7 to 2 s. **[H]** `AI_Skeleton::OnIncomingAttack` (526300), `AI_Skeleton::StartBlock` (526840)
* With object flag 0x4000 it lies under the ground and climbs out when somebody comes into range, wall or no wall. The shipped
  maps have 85 of these. **[H]** `AI_Skeleton::Init` (5260E0), `AI_Skeleton::RiseFromGround` (526870)
* At death it falls into eleven bones, and it **comes back** if they are left alone: see
  [loot-and-spawning.md](loot-and-spawning.md#skeletons-that-come-back). **[H]** `AI_Skeleton::OnDeath` (526350)

---

## 8. Beasts

### Wolves (25, 26), dog (30)

* States: wander, notice, blocked, approach, attack, howl, go home, dead. **[H]** `AI_Wolf::ChooseState` (5BF9F0)
* Walks to the target within 192 units, runs above. Bites within 5 units (row 6). Half of its tries are a bite, followed
  by a pause of 1.2 s; in the others it steps back with a growl or waits a moment. **[H]** `AI_Wolf::ApproachTarget`
  (5BF760), `AI_Wolf::StartAttack` (5BF570)
* It goes home when more than 1600 units away. **[H]** `AI_Wolf::Init` (5BEDA0)
* **A hit widens its notice range for 20 s**, to 1.5 times the distance of the attacker if that is more than before, or
  to four times the old range if no attacker is known. An arrow from far away does wake it. **[H]** `AI_Wolf::OnHit`
  (5BFCA0)
* A **dog** warns first. It comes near or barks. The first hit makes it angry and it bites, but only for 1 to 5 damage (row 4); a second hit sends it
  home. **[H]** `AI_Dog::OnHit` (44C7D0), `AI_Dog::StartAttack` (44C600), `AI_Dog::OnAnimEvent` (44C9F0)

### Hellhound (27) and ice hound (44)

Both move like wolves and cast from up to 768 units.

| | hellhound | ice hound |
|---|---|---|
| bites within | 15 units, row 22 | 20 units, row 23 |
| spell | 15 Fireball | 20 Freeze; half of them at the place, not at the target, which has no effect |
| after a spell | 4 s pause | 5 s pause |
| mana | filled up before each cast | the same |
| special | object flag 0x4000: only one spell | half transparent |

`AI_Hellhound::StartAttack` (4AFE40), `AI_IceHound::StartAttack` (4BC860) **[H]**. After each spell of the hellhound a
coin decides whether it next wants to bite or to cast; after a bite it may always cast. After a cast the reach of the
ice hound drops from 768 to 20 units, and only a bite sets it back. So it casts once, runs to the target, bites, and may
then cast again. Its pause of 200 s is lost: the time already gone is subtracted again in every frame, so at 60 frames
per second it ends after about 2.6 s ([UR-009](../CODE_REVIEW.md#ur-009)). **[H]** `AI_IceHound::Update` (4BC810)

### Rats (20, 21)

* **Giant rat**: bites within 50 units (row 5, poison). It decides only every eleventh frame. On map 41 rats without
  object flag 0x4000 do not chase. **[H]** `AI_GiantRat::Update` (4A7820), `AI_GiantRat::StartAttack` (4A7D40)
* **Small rat**: looks for food within 320 units (cheese, bread, ham, pie, cabbage, trout and others) that no enemy is
  near. After 10 s the food is scraps, after 30 s it is gone. So rats eat what the player leaves lying. It flees when
  an enemy comes near or when it is touched. **[H]** `AI_SmallRat::FindFood` (52E600), `AI_SmallRat::EatFood` (52E7B0),
  `AI_SmallRat::ChooseState` (52E060), `AI_SmallRat::OnUsed` (52EBC0)

### Spiders (23, 24, 52)

* **Giant spider**: inside R/2 it shoots a web, inside R/4 it comes to bite (50 units, row 12, poison). The web flies 700
  units per second and **holds the target for 4.5 s**. It does not go farther than 2/3 R from home. **[H]**
  `AI_Spider::ChooseState` (4A8D70), `AI_Spider::ShootWeb` (4A9380), `AI_Spider::UpdateTargetWeb` (4A9A20)
* **Phase spider**: slightly transparent (40 of 255). Inside R/3 it jumps to the target and leaves fading images; nearer
  than 50 units it jumps to one side. Every hit makes it jump again. Its bite is row 12, like the giant spider's: the
  constructor sets row 25, but the first update replaces it. **[H]** `AI_PhaseSpider::Phase` (5066D0),
  `AI_PhaseSpider::OnHit` (506670)
* **Small spider**: goes for the enemy as soon as it is in range; no web. Row 24. **[H]** `AI_SmallSpider::ChooseState` (52F0B0)

### Flyers: what bats, vulture and birds share

`AI_Flying::Update` (492350): they change between flying about and resting. Flying is a chain of short random courses. The
chance to turn home grows with the distance from it. They bite what they **bump into**, not what they aim at. A hit wakes
a resting one. **[H]**

### Bats (1, 2)

* The **giant bat** has no hunting state. It only flies and rests, and bites when it bumps into an enemy (row 26). **[H]**
  `AI_GiantBat::AI_GiantBat` (4A7570), `AI_Flying::ChooseState` (493B90)
* The **vampire bat** hunts in 80 % of its choices (row 27, poison). Once a second it measures the light at its target. If it
  is bright, or if it is day and outdoors, it breaks off. **A torch or light spell protects.** Night is 18:30 to 5:30. After the
  first hit it ignores light for good; the code compares the health with 25.0 where 25 % was meant. **[H]**, the
  intention **[M]**. `AI_VampireBat::StartAttack` (5B2E00), `AI_VampireBat::GetTargetBrightness` (5B2F30), `AI_VampireBat::OnHit` (5B2D50)

### Vulture (3)

* Next state: 20 % fly about, 30 % wide circles, 50 % go to entrails within its home range. Only when there are none does it
  attack (row 6). Each piece is reserved for one bird. **[H]** `AI_Vulture::ChooseState` (5B55C0), `AI_Vulture::FindLandingSpot` (5B45A0)
* When any creature in the loaded area dies, it decides anew after 2 s: entrails if there are any, else circles. If the dead
  one was a vulture, it attacks. **[H]** `AI_Vulture::OnNpcDied` (5B57A0)

### Crusty the crab (4)

* It threatens inside R, approaches inside 0.7 R and attacks within 10 units with one or both claws. Three times in four
  it attacks again. **[H]** `AI_Crusty::ChooseState` (442CF0), `AI_Crusty::StartAttack` (443180)
* A hit with special effect 7 **throws it on its back** for 3 to 6 s, and then every kind of damage counts **ten times**.
  Heavy two-handed weapons (Warhammer, Battleaxe) have this effect in attack mode 2. **[H]** `AI_Crusty::FlipOnBack` (443380),
  the weapon part **[M]**

### Creeper plant (19)

Bites within 64 units (row 14), spits up to 400 units. The spit stuns for 3 s. If it lands on open ground of a certain kind, a
**new plant** grows there; each plant can do this once. **[H]** `AI_CreeperPlant::ChooseState` (441300), `AI_CreeperPlant::UpdateSpit` (441960)

### Chest mimic (17)

A chest that cannot be hurt until somebody opens it. Then it bites within 50 units (row 19). Dead, it turns into a real chest with gold and
gems. **[H]** `AI_ChestMimic::WakeUp` (4373A0), `AI_ChestMimic::StartAttack` (437420), `AI_ChestMimic::ReplaceWithChest` (436F60)

---

## 9. Undead, demons and magical creatures

### Zombie (8), Leggy (47), Torsoid (48)

* Slow. Reach 20 units, row 7 with poison, 2 to 4 s between blows. About half of the hits stagger it and stop its attack.
  **[H]** `AI_Zombie::StartAttack` (5C1A50), `AI_Zombie::OnHit` (5C18C0)
* A dead zombie falls into **two new creatures**, legs and upper half, and both fight on in the same way. The parts of a
  charmed zombie are charmed too. **[H]** `AI_Zombie::SplitIntoParts` (5C14B0)

### Liche (46)

* It fades out as soon as it has a target. **Unseen** it casts only Lightning Bolt; its bones show for a moment at each cast.
  **[H]** `AI_Liche::ChooseAction` (4D4A60), `AI_Liche::StartAttack` (4D4B20)
* **A hit makes it appear.** It then stays visible for 8 to 15 s. **[H]** `AI_Liche::OnHit` (4D4DA0), `AI_Liche::Update` (4D47C0)
* **Visible** it calls zombies, up to three at a time; with three alive it casts Lightning Bolt. A hit during a cast breaks
  the spell off. **[H]** `AI_Liche::FindFreeMinionSlot` (4D57C0)
* 1 to 5 s between spells; the mana is filled up before each. Half of the bolts go to the place where the target stands, so
  moving helps. **[H]** `AI_Liche::OnSpellFinished` (4D50A0)
* Visible, it moves away when the enemy is nearer than R/4; unseen, it changes place from time to time at any distance.
  It goes to 50 to 75 % of R. It walks there; it does not teleport. **[H]** `AI_Liche::StartRepositioning` (4D5280)

### Demons (5)

* While it is not fighting it fades out within about a second and is then invisible and cannot be hurt. When it sees an
  enemy within 2/3 R it appears with a flash, waits 3 s and attacks. **[H]** `AI_Demon::UpdateFadeIn` (448BF0; the name
  is wrong)
* It calls a **hellhound**, one time in 21 a **goat**. While the helper lives, and for at least 8 s, the demon **cannot be hurt**.
  The Demon Triumvirate (107) never has this protection. **[H]** `AI_Demon::SummonMinion` (448E50), `AI_Demon::UpdateMinions` (448D20)
* The next call comes after 30 s at the earliest. With a helper it taunts or steps aside, without one it fights: within 50 units,
  row 20. From the third lost helper on it fights itself in half of its turns, with each further one more often. **[H]** `AI_Demon::ChooseAttack` (4486A0), `AI_Demon::FightMelee` (4492F0)
* It gives up when it is more than R from home, blocked, or has lost sight. **[H]** `AI_Demon::ShouldKeepApproaching` (449820)

### Slasher Demon (6)

* A **cloud** surrounds it and takes 30 points of damage. While it is there only fire, cold, lightning and two rarer kinds
  of damage count; blades, blunt weapons, arrows and pure magic do nothing. When it bursts, the normal table counts.
  It comes back after 90 s (ten game minutes). **[H]** `AI_SlasherDemon::Update` (528FE0), table 84F0C8
* It casts Lightning Bolt every 3 to 5 s. The code carefully picks the best known spell and then casts Lightning Bolt anyway.
  **[H]** `AI_SlasherDemon::OnAnimEvent` (5299F0)
* It moves 100 to 200 units at a time and stays within 200 units of home. With object flag 0x4000 it does not circle. **[H]**
  `AI_SlasherDemon::PickMovePoint` (529C30), `AI_SlasherDemon::Circle` (529890)

### Gazer (12)

Attacks from 0.7 R, bites within 64 units (row 15). A random one of its **five eyes** fires. One eye casts Fireball (98 %) or Ring of Fire
(2 %), the others shoot bolts. Mana is filled up before each spell. **[H]** `AI_Gazer::ChooseState` (4A5160), `AI_Gazer::FireEye` (4A5B90)

### Spirit (13)

Touches within 20 units, then waits 4 to 7 s. The touch takes 5 to 10 **mana**, no health. Bodies pass through it. **[H]**
`AI_Spirit::StartAttack` (4A6E90)

### Magic dart (55)

Hovers and turns; the nearer the target, the faster. When it faces the target and the way is free it charges, does row 16 and is gone. If it
misses, it aims again. It aims at least one second, so stepping behind something helps. **[H]** `AI_MagicDart::UpdateAim` (4DE710),
`AI_MagicDart::CanCharge` (4DEB00), `AI_MagicDart::UpdateCharge` (4DE7F0)

---

## 10. Gargoyles, dragons and Zhah

### Gargoyle drone (9)

A staff fighter like the ninja. One time in five it starts a series: this blow and three to five more, 35 % faster. **[H]** `AI_GargoyleDrone::StartAttack` (4A15B0)

### Winged gargoyle (10)

* Comes to 500 units and throws balls that look like fire but do no fire damage, when the target is within 20 degrees of
  straight ahead. With object flag 0x4000 it wants to be within 100 units and lands again when there is no enemy.
  **[H]** `AI_WingedGargoyle::ChooseState` (4A37B0), `AI_WingedGargoyle::OnEffectEvent` (4A41D0)
* On the ground with a target it takes off at once. It has a blow for the ground, but that does no damage and is hardly ever
  seen. **[M]** `AI_WingedGargoyle::Update` (4A3180)

### Dragons (7)

* They watch the distance to **the Avatar**, whoever the target is: "warn" inside R, "fight" inside 0.8 R (R is 1200 if the record
  says 0). **[H]** `AI_Dragon::Update` (4507B0)
* States (`AI_Dragon::ChooseState`, 450530) **[H]**, the names **[M]**:

| state | meaning | goes to |
|---|---|---|
| 0 | flying about | 6 when near; else one time in five to 1 |
| 1 | resting on the ground | 7 when near, 10 when in warn range |
| 10 | warning, on the ground | 7 when near, 1 when the Avatar leaves the warn range |
| 7 | taking off | 6 |
| 6 | manoeuvring | 2 when near; 1 when the Avatar has left or after 1 to 2 s |
| 2 | attacking | 6 when the Avatar leaves |

* **Fire**: a ball of fire, 35 to 55 damage in a radius of 70, at most every 6 s. In between it changes place now and
  then: 100 to 200 units, or home when it is more than 200 units away from it. **[H]** `AI_Dragon::StartAttack` (450B10),
  `AI_Dragon::OnEffectEvent` (451580), `AI_Dragon::ChooseFlightPoint` (4518D0)
* With object flag 0x4000 it is a guard and attacks from its place without taking off. **[H]**

### Zhah (11)

Four actions (`AI_Zhah::ChooseState`, 4A19F0) **[H]**:

| chance | action |
|---|---|
| 1/2 | spell 47, a big stone; 3 s pause; costs no mana (`AI_Zhah::CastSpell`, 4A2280) |
| 1/4 | throws an egg: 10 to 15 damage, flies 650 units per second, leaves slime (`AI_Zhah::BreakEgg`, 4A2AC0) |
| 1/8 | strikes the ground: the picture shakes and **the target falls, at any distance**, without damage (`AI_Zhah::OnAnimEvent`, 4A1F70) |
| 1/8 | threatens |

---

## 11. Water, ships and harmless animals

### Fish

`AI_Fish::Update` (540020) **[H]**. All fish swim in short courses, keep 25 units above the ground and 20 below the surface and turn home
more often the farther away they are.

| fish | behaviour |
|---|---|
| Small fish (31), school (51) | flee within 640 units: 100 to 200 units ahead and a little to the side, whatever the direction of the danger. Else swim; now and then one jumps at the surface. `AI_SmallFish::ChooseState` (52D790), `AI_Fishschool::ChooseState` (491D50) |
| Predatory fish (32) | attacks within 640 units: some seconds straight at the prey, some at random; bites what it bumps into (row 9). `AI_PredatoryFish::ChooseState` (516AF0), `AI_Fish::StartAttack` (540970) |
| Sea monster (45) | comes to the surface, spits from the head (20 to 35 damage, at most every 6 s), dives and comes up elsewhere. `AI_SeaMonster::StartAttack` (522E00), `AI_SeaMonster::OnEffectEvent` (522D50) |

The sea monster's "near" test compares squares: the squared distance with 0.8 x R². "Near" is therefore inside 0.89 R. A
second test in the same function compares the squared distance with the plain R, so it is true only within √R, 50 units
for the R of 2500 in the shipped file. `AI_SeaMonster::Update` (5226E0) **[H]**

### Ships

* **Pirate ship** (53): fires at targets 1000 to 1700 units away. **Nearer than 1000 units it cannot shoot.** **[H]**
  `AI_PirateShip::CanAttack` (507650). The pirate on deck is decoration. **[M]** `AI_PirateShip::Init` (5072E0)
* **NPC ship** (54): does not think, cannot be hurt, carries a light. **[H]** `AI_NpcShip::Init` (495960)

### Harmless animals

None of these fight.

| animal | behaviour | function |
|---|---|---|
| Goat, pig | wander, eat, bleat; after a hit run 4 to 8 body radii away from the side of the hit; every 10-60 s a chance to go home of distance / 500 | `AI_Goat::Update` (5C0860), `AI_Goat::Flee` (5C0E70) |
| Chicken | runs when the Avatar is within 64 units; else pecks (1/2), turns or looks round every 1-4 s | `AI_Chicken::UpdateIdleAction` (437A00) |
| Swan | swims away within 64 units | `AI_Swan::UpdateIdleAction` (53F580) |
| Dragonfly | flies 100-200 units away within 64 units; else flies, turns, hovers 1-2.5 s | `AI_Dragonfly::UpdateIdleAction` (451C80) |
| Songbird | sings every 3-8 s; silent and on its perch from 18:30 to 5:30; leaves when the Avatar is within 600 units | `AI_Songbird::UpdateLanded` (532440), `AI_Songbird::SetState` (532550) |
| Butterfly | flies and rests on flowers within 300 units of home | `AI_Butterfly::AI_Butterfly` (430600) |

---

## 12. Data or code

| what | where | changeable without a patch |
|---|---|---|
| AI class of a creature | record +0x44 in `runtime/NPC.FLX` | yes; -1 makes it inert. New games only: a saved game has its own records |
| aggressive or not | record +0x48 bit 0x8000000 | yes |
| notice range, field of view, close zone | record +0x54, +0x56, +0x57; property 0x45 per object | yes |
| health | record +0x34, +0x38; property 0x10 per object | yes |
| no part in fights | property 0x43 = 1 or 0xFFFF | yes |
| sides | link number of the placed object | yes, but scripts use link numbers too |
| friendly to the Avatar | record +0xC4 bit 0x2000 | yes |
| natural damage | property 0x76 | yes; not for spit, fire, eggs, bolts and spells |
| defence | property 0x77, record +0x26 | yes |
| spells of mages | properties 0x72, 0x73 | yes; no effect on the Slasher Demon |
| shut-down time of wyrmguards | property 0x75 with object flag 0x4000 | yes |
| weapon of a person | first fitting item it carries | yes; the standard weapon is code |
| what it does in peace | property 0x44 and the schedules | the choice yes, the activities no |
| states, pauses, distances in the sections above | code | no |

**Object flag 0x4000** means something different for each class: under the ground (skeleton), hold the position (archer,
mage, dragon, Slasher Demon), one spell only (hellhound), can be shut down (wyrmguard), chases on map 41 (giant rat),
aims straight (Guardian), near fighter that lands (winged gargoyle), has already spread (creeper plant), has been opened
(chest mimic). **[H]**

**Open:** who uses kind 50, natural rows 3, 8, 18 and 25, and the use of attack-mode damage by creatures with special
weapons.
