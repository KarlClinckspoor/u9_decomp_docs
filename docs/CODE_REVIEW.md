# Code review of the original program (u9.exe)

Reviewed on 2026-12-23; [UR-157](#ur-157), UR-158 and [UR-159](#ur-159) were added on 2026-12-24. [UR-160](#ur-160), [UR-161](#ur-161), [UR-162](#ur-162) and [UR-163](#ur-163) were added on 2026-12-26 and seen in the running game, [UR-164](#ur-164) and [UR-165](#ur-165) on 2026-12-27. The matched source keeps every fault; our clang build (`u9_clang.exe`) can correct 18 of them, each by a switch ([section 9](#corrected-by-switches)). **Most findings were not tried in the running game**. Tried were only UR-001, 002, 003, 005, 006, 007, 012, 015, 017, 157 and 159 on 2026-12-24, and UR-004, 008 and 009 on 2026-12-25. For all others, what the player sees is worked out from the code and the game data.

Contents: [1 What was reviewed](#1-what-was-reviewed) · [2 How](#2-how) · [3 Limits](#3-limits) · [4 Summary](#4-summary) · [5 Findings](#5-findings) · [6 Systematic causes](#6-systematic-causes) · [7 Checked and dropped](#7-checked-and-dropped) · [8 Fragile spots of the reconstruction](#8-fragile-spots-of-the-reconstruction) · [9 Recommendations](#9-recommendations)

## 1. What was reviewed

The C++ source of Ultima IX's `u9.exe` (version 1.19f), recovered by decompilation. Compiled with Visual C++ 5, 10,146 functions give exactly the machine code of the original; one function differs in 3 instructions ([section 8](#8-fragile-spots-of-the-reconstruction)). **A fault described in sections 4 to 7 is therefore a fault of the original program**, not of the reconstruction. Faults that belong only to the reconstruction are in section 8.

Conversations and shop lists are included where the fault is in the program or in the shipped data. Map scripts are not.

## 2. How

While the functions were named, notes were written about everything that looked wrong: about 380 remarks. This review started from them, treating each as a claim and not as a fact.

* **Critical and high**: checked in the original machine code, with the way that leads there: who calls it, and can it happen in the shipped game? For each one an attempt was made to refute it. Where only the source was read, the entry says so.
* **Medium**: checked in the source and in the callers, many also in the machine code.
* **Low**: a list. The entries with a tick were checked again; the others are taken from the notes.

**Severity** goes by what a player notices.

| Severity | Meaning |
|---|---|
| critical | crash, a lost or damaged saved game, or the game cannot be finished |
| high | a feature works wrongly in normal play |
| medium | rare, small, or only under special conditions |
| low | no visible effect, damaged files only, or unused code |

**Confidence**: *confirmed* = the code does this and the way to it exists in the shipped game; *likely* = the code is certain, but part of the way or of the effect is reasoned; *possible* = the code is certain, but it may be intended or may never happen.

## 3. Limits

* No run of the game, except for [UR-001](#ur-001), [UR-002](#ur-002), [UR-003](#ur-003), [UR-004](#ur-004), [UR-005](#ur-005), [UR-006](#ur-006), [UR-007](#ur-007), [UR-008](#ur-008), [UR-009](#ur-009), [UR-012](#ur-012), [UR-015](#ur-015), [UR-017](#ur-017), [UR-157](#ur-157) and [UR-159](#ur-159) to [UR-165](#ur-165). Effects such as "crash" mean: the program reads or writes at an address that is not valid.
* **Frame rate.** The main loop, `GameTick::Run` (49CEF0), waits until `GetTickCount` has changed. On Windows NT and its successors that clock normally moves in steps of 10 to 16 ms, so the game runs at no more than about 64 to 100 frames per second there. Faults that need more than 100 or 200 frames per second appear only where the clock is finer (another system, a compatibility layer, a port). Numbers "per frame" below name the frame rate they are meant for.
* Which objects, links and scripts the maps contain was not searched. Where this decides whether a fault appears, the entry says so.

## 4. Summary

2 critical, 15 high, 60 medium and 80 low findings. Ten claims did not hold as written ([section 7](#7-checked-and-dropped)). The number UR-072 is no longer used.

| Id | Severity | Where | What | Confidence |
|---|---|---|---|---|
| [UR-001](#ur-001) | critical | `SerpVenomEffect::SerpVenomEffect` (638540) | A game saved while silver serpent venom works crashes at every load | confirmed |
| [UR-002](#ur-002) | critical | `NpcManager::Shutdown` (4F5D60) | Loading with a locked target uses a deleted model | confirmed |
| [UR-003](#ur-003) | high | `PoisonCamCon::Load` (507DA0) | Loading a game that was saved while poisoned | confirmed |
| [UR-004](#ur-004) | high | `NpcManager::GetSideOfNpc` (4F8D10) | Shields and parries almost never stop a blow | confirmed |
| [UR-005](#ur-005) | high | `NpcRecord::ApplyEquipEffect` (4F42F0) | The Mage Shield does not protect against magic when it is put on | confirmed |
| [UR-006](#ur-006) | high | `AI_Avatar::UpdateDamageMultipliers` (418060) | Protection by intelligence is lost at every load | confirmed |
| [UR-007](#ur-007) | high | `NpcManager::LockNextTarget` (4F9340) | "Next target" often switches the lock off | confirmed |
| [UR-008](#ur-008) | high | `AvatarMovementCon::Run` (418B80) | Drowning depends on the frame rate | confirmed |
| [UR-009](#ur-009) | high | `AI_IceHound::StartAttack` (4BC860) | The ice hound casts Freeze again after 3 seconds instead of 200 | confirmed |
| [UR-010](#ur-010) | high | `Explosion_Apply` (6234E0) | The second hit of an explosion is a random number | confirmed |
| [UR-011](#ur-011) | high | `AI_SlasherDemon::OnAnimEvent` (5299F0) | The Slasher demon knows only one spell | confirmed |
| [UR-012](#ur-012) | high | `InvulnerabilityProcess::InvulnerabilityProcess` (63AD90) | A second Invulnerability potion takes the protection away | confirmed |
| [UR-013](#ur-013) | high | `SpellDeath::SpellDeath` (63DA70) | The Death spell decides by what was in memory before | confirmed |
| [UR-014](#ur-014) | high | `GenericPeasantMaleConversationProcess::Run` (68AD00) | Evening lines in conversations are never spoken | confirmed |
| [UR-015](#ur-015) | high | `KimberlyConversationProcess::Run` (6F7890) | Kimberly never gives the two vials of Serpentwyne | confirmed |
| [UR-016](#ur-016) | high | `AutomaticDoorTimer::Run` (63CC30) | Automatic double doors do not see who stands in the second half | likely |
| [UR-017](#ur-017) | high | `ObjectStore::SaveGame` (4D0DF0) | A save can miss all changes of the world without a message | likely |

The medium findings are in [5.3](#53-medium), the low ones in [5.4](#54-low).

## 5. Findings

### 5.1 Critical

<a id="ur-001"></a>
**UR-001: A game saved while silver serpent venom works crashes at every load**

* **What happens:** Every attempt to load that saved game crashes. The save is lost unless an older one exists.
* **When:** Any save made while the venom works: 30 seconds after drinking, up to 60 with more than one. **Also:** loading any other game while the venom works crashes at once.
* **Why:** The venom is a process that is saved (`SaveGame::SaveWorld` (51EC10), type 0xD2). When it is built again (`SaveGame::LoadWorld` (51EFA0)), its loading constructor runs the normal start code, `SerpVenomEffect::Init` (638840), although the drinker is not known yet. The start code asks the empty reference for its creature record (`GameObject::GetNpcRecord` (4BF6A0)) and reads near address 0. The second case: a load deletes the health panel first (`WorldGump::ClearPanels` (498170)); then the destructor of the venom, `SerpVenomEffect::~SerpVenomEffect` (6386F0), flashes that panel.
* **Where:** `SerpVenomEffect::SerpVenomEffect` (638540), `SerpVenomEffect::Init` (638840); started by `DrinkPotionProcess::StartSerpentVenom` (62D0B0).
* **How sure:** Confirmed in the machine code; both crashes seen in the clang build (the program with functions compiled anew from this source) on 2026-12-24.
* **Repair:** The loading constructor must not run the part that needs the drinker. Set the reference first, read the fields, and leave the start code out: the marks are in the saved game themselves. In the destructor, test whether the panel still exists. Tested.

<a id="ur-002"></a>
**UR-002: Loading with a locked target uses a deleted model**

* **What happens:** The game crashes during the load. If the freed memory happens to look valid, it can crash later: in the next frames, at the next load, or when it is closed.
* **When:** A game is loaded while a target is locked. From then on the deleted model is used in every frame, until a new target is locked. A new lock repairs the pointer.
* **Why:** Shutdown deletes the model of the target marker but keeps its pointer. Neither it nor `NpcManager::Init` (4F5CC0) sets the pointer to 0; only the constructor does. `NpcManager::Update` (4F72F0) turns and moves the marker in every frame if the pointer is not 0; it does not ask whether a target is locked. The next Shutdown deletes the same model again. Besides, Shutdown does not take the model out of the camera's list of drawn models, as `NpcManager::ShowTargetMarker` (4F91E0) does; the end of the load goes through that list.
* **Where:** `NpcManager::Shutdown` (4F5D60); called by `SaveGame::LoadWorld` (51EFA0) at each load and at the end. The use in every frame: 4F74CB.
* **How sure:** Confirmed in the machine code. The crash during the load was seen in the original program on 2026-12-24, with the Avatar itself locked by a test script.
* **Repair:** Take the model out of the camera's list (`Camera::RemoveModel` (55FA60)), delete it, then set the pointer to 0. Setting the pointer alone is not enough. Tested.

### 5.2 High

<a id="ur-003"></a>
**UR-003: Loading a game that was saved while poisoned**

* **What happens:** The green edge of the screen jumps or is missing. In rare cases the game reports an error and the save can never be loaded.
* **When:** Saved while the Avatar is poisoned. The rare case needs the end of a 4096-byte file buffer to fall inside a certain 14 bytes: about 1 in 300 of these saves.
* **Why:** For the present file version the last five fields are **written** instead of read. The old C library does not refuse this: it puts the 14 bytes into the read buffer and moves on, so the place in the file stays right. Only at the end of the buffer does the write fail; then the rest of the load is skipped.
* **Where:** `PoisonCamCon::Load` (507DA0), counterpart `PoisonCamCon::Save` (507CD0); process started by `NpcManager::ApplyPoison` (4F9850).
* **How sure:** Confirmed in the machine code, with the library functions. The rate is calculated.
* **Repair:** Call the read function (`SaveGame::Read` (5221B0)) five times instead of the write function (`SaveGame::Write` (522160)).

<a id="ur-004"></a>
**UR-004: Shields and parries almost never stop a blow**

* **What happens:** A raised shield does nothing against an attacker who looks at his victim, from whichever side he strikes. This holds for the Avatar and for creatures. The flinch animation is always the one for a blow from behind.
* **When:** Every hit in close combat.
* **Why:** A block needs the answer "front". The side is worked out from the direction attacker to victim and the stored rotation of the **attacker**; it should be that of the victim. A stored rotation is the heading plus 180 degrees (`UAMovementCon::UpdateRotation` (5829D0)), so an attacker who looks at his victim always gives "behind". "Front" comes out only if he looks away from the victim.
* **Where:** `NpcManager::GetSideOfNpc` (4F8D10); used by `NpcManager::ApplyMeleeDamage` (4F79D0) and `NpcManager::ApplyNaturalDamage` (4F82F0), and then by `AI_Humanoid::BlocksWeaponAttack` (4B8CF0).
* **How sure:** Confirmed in the machine code. Tried in the clang build on 2026-12-25, with the Mage Shield (40 %) and a creature that looks at the Avatar: 0 of 30 blows from the front blocked; repaired 10 of 30 from the front and 0 of 30 from behind. An earlier version of this page said that blocks also work from behind; that was wrong, because it left out the 180 degrees.
* **Repair:** Use the direction of the victim, as `NpcManager::GetSideOfPoint` (4F8E70) does.

<a id="ur-005"></a>
**UR-005: The Mage Shield does not protect against magic when it is put on**

* **What happens:** The shield should take 10 points off damage by fire, cold, lightning and two more kinds. Putting it on changes nothing; it only blocks.
* **When:** Always, unless intelligence happens to rise while it is worn.
* **Why:** Effect 9 should work out the damage values again. The code compares the **address of a function** with 0 instead of calling the function, so this branch never runs. The Mage Shield (type 0x1348) is the only item with effect 9.
* **Where:** `NpcRecord::ApplyEquipEffect` (4F42F0) (test at 4F4764) and `NpcRecord::RemoveEquipEffect` (4F4910); the function that never runs from here is `AI_Avatar::UpdateDamageMultipliers` (418060).
* **How sure:** Confirmed in the machine code and in the item table. Tried in the clang build (the program with functions compiled anew from this source) on 2026-12-24: the factor for magic stays 1.0 with the shield on; repaired it is 0.9, and 1.0 again without the shield.
* **Repair:** Call the function that the comparison names, or remove the test. Tested.

<a id="ur-006"></a>
**UR-006: Protection by intelligence is lost at every load**

* **What happens:** Intelligence lowers magic damage to 95, 90 and 80 per cent. After loading a game the Avatar takes full damage again.
* **When:** Every load, until intelligence is raised the next time.
* **Why:** The values are worked out only when intelligence rises (`NpcRecord::IncreaseIntelligence` (4F4120)). They are not saved (`AI_Avatar::Save` (416490), `AI_Avatar::Load` (416660), `AI_Base::Load` (43C760)), and a new AI object starts with 1.0 (`AI_Base::AI_Base` (43BFF0)). Nothing works them out after loading.
* **Where:** `AI_Avatar::UpdateDamageMultipliers` (418060)
* **How sure:** Confirmed in the machine code; all callers were searched. Tried in the clang build (the program with functions compiled anew from this source) on 2026-12-24: with intelligence 3 the factor is 0.8 before and 1.0 after a load; repaired it stays 0.8.
* **Repair:** Work the values out once at the end of loading. Tested.

<a id="ur-007"></a>
**UR-007: "Next target" often switches the lock off**

* **What happens:** Instead of going on to another enemy, the target lock ends.
* **When:** When the next enemy in the list is hidden or too far away, or when the present one is the last.
* **Why:** Only the one enemy after the present target is tested. If it does not fit, the loop runs to the end of the list. The line that should start again with the first enemy can then never be reached.
* **Where:** `NpcManager::LockNextTarget` (4F9340); called by `KeyCommand_ToggleTargetLock` (4F5830), `KeyCommand_NextTarget` (4F58D0) and `NpcManager::RemoveAI` (4F7010).
* **How sure:** Confirmed in the machine code. Tried in the clang build (the program with functions compiled anew from this source) on 2026-12-24: with two enemies the lock goes first, second, none; repaired it goes round. The test for sight was switched off for this.
* **Repair:** Go on testing after the present target and then from the start of the list, until the present one is reached again. Tested.

<a id="ur-008"></a>
**UR-008: Drowning depends on the frame rate**

* **What happens:** Without breath the Avatar loses 1 hit point **per frame**: 30 a second at 30 frames, 60 at 60. In the deep sea (map 9) it is 20 per frame, which kills almost at once.
* **When:** Whenever the breath is used up. The breath itself is counted by time.
* **Why:** A pause of 100 ms is set once. After it has run out, it is never set again, so each following frame does damage. Ten hits a second were probably meant.
* **Where:** `AvatarMovementCon::Run` (418B80); damage by `NpcRecord::TakeEnvironmentDamage` (4F3660).
* **How sure:** Confirmed in the machine code. Tried in the clang build on 2026-12-25: 20 frames of 30 ms without breath cost 17 hit points, repaired 6.
* **Repair:** Add 100 ms to the timer after each hit.

<a id="ur-009"></a>
**UR-009: The ice hound casts Freeze again after 3 seconds instead of 200**

* **What happens:** The ice hound freezes far more often than its data says, and more often on faster computers.
* **When:** Every fight with an ice hound: about 2.6 s pause at 60 frames per second.
* **Why:** Each frame takes off the whole time since the cast, not the time since the last frame. The start time never moves on.
* **Where:** `AI_IceHound::Update` (4BC810), `AI_IceHound::StartAttack` (4BC860)
* **How sure:** Confirmed in the machine code; the 2.6 s are calculated. Tried in the clang build on 2026-12-25: at 20 frames per second the pause of 200 s is over after about 4.5 s; repaired, 194 s are left after 5.5 s.
* **Repair:** Set the start time to "now" in every frame, or compare the clock with an end time.

<a id="ur-010"></a>
**UR-010: The second hit of an explosion is a random number**

* **What happens:** Things and creatures near the centre get a second damage that jumps between nothing and 127 and does not follow the distance.
* **When:** Every strong explosion, for example the cannonball (`Cannonball_OnImpact` (5EA320)).
* **Why:** Power x (radius - distance) x 3 reaches 30,000 for the cannonball. It is cut to a signed byte and only then limited to 255. The limit never applies; half of the values are negative.
* **Where:** `Explosion_Apply` (6234E0) (cut at 6237DE)
* **How sure:** Confirmed in the machine code.
* **Repair:** Limit the number first, then convert it.

<a id="ur-011"></a>
**UR-011: The Slasher demon knows only one spell**

* **What happens:** The Slasher always throws lightning bolts.
* **When:** Every spell of the Slasher.
* **Why:** A long choice by mana, damage and cost stores a spell, but the call casts the fixed number 10.
* **Where:** `AI_SlasherDemon::OnAnimEvent` (5299F0) (constant at 529BB2)
* **How sure:** Confirmed in the machine code.
* **Repair:** Pass the chosen spell to the call.

<a id="ur-012"></a>
**UR-012: A second Invulnerability potion takes the protection away**

* **What happens:** Drinking a second purple potion while the first works ends the protection instead of lengthening it.
* **When:** Whenever two are drunk within the time of the first.
* **Why:** The second one adds 5 s to the running process and ends its own, whose destructor clears the mark "invulnerable". The running process sets the mark again only if **all** marks of the creature are 0, which is seldom so: a negation stands in the wrong place.
* **Where:** `InvulnerabilityProcess::InvulnerabilityProcess` (63AD90), `InvulnerabilityProcess::~InvulnerabilityProcess` (63AFE0), `InvulnerabilityProcess::Run` (63AF60)
* **How sure:** Confirmed in the machine code. Tried in the clang build (the program with functions compiled anew from this source) on 2026-12-24: with the second potion two seconds after the first the mark is gone at once; repaired it lasts ten seconds.
* **Repair:** Test only the one mark in Run. Better: clear it in the destructor only if this process set it. Testing the one mark in Run is enough. Tested.

<a id="ur-013"></a>
**UR-013: The Death spell decides by what was in memory before**

* **What happens:** The same cast on the same creature does 100 damage or its full health.
* **When:** Every cast of Death on a target with more than 100 hit points.
* **Why:** The limit of 100 is tested on the damage field **before** it has a value. The health of the target was meant.
* **Where:** `SpellDeath::SpellDeath` (63DA70) (test at 63DB8C)
* **How sure:** Confirmed in the machine code. How often each case comes is open.
* **Repair:** Set the field from the health of the target, then test it.

<a id="ur-014"></a>
**UR-014: Evening lines in conversations are never spoken**

* **What happens:** Peasants, guards, townswomen and James never say what they have for the evening. Travellers never speak of the night.
* **When:** Always.
* **Why:** The hour is given as 0 to 23 (`ConversationProcess::GetGameHour` (61AF90)) but compared with 1700 and 1800. The travellers ask for "after 1700 **and** before 600", which no clock can fulfil.
* **Where:** `GenericPeasantMaleConversationProcess::Run` (68AD00), `GenericPeasantFemaleConversationProcess::Run` (68B250), `GenericGuardConversationProcess::Run` (68C2D0), `TrinsicGenericFemaleConversationProcess::Run` (6ACEA0), `JamesConversationProcess::Run` (69E420), `WorldTravelerGenericMaleConversationProcess::Run` (66E4D0), `WorldTravelerGenericFemaleConversationProcess::Run` (66EAB0)
* **How sure:** Confirmed in the machine code at ten places.
* **Repair:** Constants 17, 18 and 6 instead of 1700, 1800 and 600; for the travellers also "or" instead of "and".

<a id="ur-015"></a>
**UR-015: Kimberly never gives the two vials of Serpentwyne**

* **What happens:** The reward after the serpent is free is never handed over.
* **When:** Always.
* **Why:** The step runs only if flag 61 is set, and flag 61 is set only in this step. The item number is wrong as well: 0x38A, a type without a name, and not 0xC3A.
* **Where:** `KimberlyConversationProcess::Run` (6F7890), state 25
* **How sure:** Confirmed in the machine code: no other conversation touches the flag. That no trigger script sets it is taken from the notes. Tried in the clang build (the program with functions compiled anew from this source) on 2026-12-24: in state 25 neither the flag nor an item arrives; repaired, both do.
* **Repair:** Turn the test round ("not yet given") and correct the item number. The number alone is not enough: `ConversationProcess::GiveItemQuantity` (61A920) only adds to an item that is already carried ([UR-159](#ur-159)); `GiveItemToNpc` (61A5A0), called twice, works. Tested.

<a id="ur-016"></a>
**UR-016: Automatic double doors do not see who stands in the second half**

* **What happens:** The door closes on the Avatar, or stays open without a reason.
* **When:** At the second half of an automatic double door.
* **Why:** The distance to the second half is measured to a position that was never read. The first half does it right.
* **Where:** `AutomaticDoorTimer::Run` (63CC30)
* **How sure:** Confirmed in the code. How visible it is depends on the leftover value.
* **Repair:** Read the position of the second half before measuring.

<a id="ur-017"></a>
**UR-017: A save can miss all changes of the world without a message**

* **What happens:** The saved game looks fine, but taken, moved and dropped things are back in their old places after loading.
* **When:** When the files of the fixed objects in the game folder cannot be opened **for writing**: a protected folder, files copied from a CD with the mark "read only".
* **Why:** Before the changed objects are written, the file of the fixed ones is opened with write access too, although it is not changed. If this fails, nothing of the map is written. `SaveGame::SaveWorld` (51EC10) does not look at the result.
* **Where:** `ObjectStore::SaveGame` (4D0DF0)
* **How sure:** The code is confirmed in the machine code. Whether it happens depends on the installation, so it is not rated critical.
* **Repair:** Do not open the fixed file for writing, and pass the error on to the player.

### 5.3 Medium

Fixes are given in a few words. C = confidence: c confirmed, l likely, p possible.

**Combat, creatures and damage**

| Id | Where | What | Repair | C |
|---|---|---|---|---|
| UR-018 | `AI_VampireBat::OnHit` (5B2D50) | The health of the vampire bat (a ratio, at most 1) is compared with 25.0. The test is always true: at the first hit every bat attacks and no longer avoids light. | compare with 0.25 | c |
| UR-019 | `Usecode_TouchFireball` (659A30), `Usecode_TouchFireTrap` (659AF0), `Usecode_TouchSpike` (5EB470), `Usecode_TouchFireMissile` (633200) | Trap damage from property 0x10 is cut to a signed byte before the limit. From 128 (fire traps from 43, as it is tripled) the damage is negative. Needs such a value on the map. | limit first | l |
| UR-020 | `Arrow_ExplodeFire` (517040), `Arrow_ExplodeMana` (517160) | The explosion of fire and mana arrows names the arrow as attacker, not the shooter. Who shoots at something nearer than 64 or 128 units is hurt too, and nobody knows who attacked. | pass the shooter | c |
| UR-021 | `Usecode_DefaultDamage` (623B60) | A thing loses durability only if the damage is **smaller** than what is left. A strong blow never breaks a normal item. | treat larger damage as "destroyed" | c |
| UR-022 | `CombatMult::ApplyMultiplier` (449F10) | Factors of 0 are left out of the product. A creature immune to one of two damage kinds takes the full other one. | decide by kind | p |
| UR-023 | `SpellDeath::Run` (63E130) | Death: damage per frame is cut to a whole number, so part of it is lost at high frame rates. | keep the rest | c |
| UR-024 | `NpcObjectTable::InitNpc` (4F29D0) | The last free creature record counts as "none": 159 spawned creatures at most, not 160. The next one stands still without AI. | compare with "less than" | c |
| UR-025 | `AI_Liche::Save` (4D47A0), `AI_Liche::Load` (4D47B0) | The Liche saves only its base part. After loading it has forgotten its form, timers and helpers, and can call three more. | save the fields | l |
| UR-026 | `AI_GiantRat::Save` (4A7FE0), `AI_GiantRat::Load` (4A8140) | The giant rat saves constants instead of its state. | save the fields | c |
| UR-027 | `SkeletonReform::CollectBones` (527500) | Skeletons: for each bone only the first one near is looked at. Two skeletons that died side by side can stop each other from rising. | go on to the next bone | c |
| UR-028 | `AI_SlasherDemon::Update` (528FE0) | The Slasher's ether cloud returns only on one exact day. If the demon is not updated then, it never returns. | "day or later" | l |
| UR-029 | `AI_Wolf::Update` (5BEEF0), `AI_Wolf::UpdateBlockedTimer` (5C0380) | Wolves and dogs: the 5 s wait at a blocked way ends after about two frames, because the whole clock is taken off. | compare with the clock | c |
| UR-030 | `AI_Chicken::UpdateIdleAction` (437A00), `AI_Dragonfly::FlyToRandomPoint` (451E90), `AI_Swan::OnMoveEnded` (53FB30) | Chicken, dragonfly and swan: degrees added to radians. They turn to nearly fixed directions of the world. | convert the turn alone | c |
| UR-031 | `AI_Avatar::GetAimPitch` (4181D0) | Aiming: "within 45 degrees" is asked with 45, but `AI_Base::IsFacingNpc` (43DDB0) expects radians. The test always passes. | 0.785 instead of 45 | c |
| UR-032 | `AI_SeaMonster::Update` (5226E0) | Sea monster: the second of two tests for "near" compares the **squared** distance with the plain radius R (normally 1200). It is true only within about 35 units instead of 1200. The first test, squared distance against 0.8 x R x R, is right. | square the radius | c |
| UR-033 | `HighwayManager::MoveAlongHighway` (4B5E50) | Travellers on roads outside the loaded area: the shorter axis is scaled with the already cut longer one. They leave the road for a while. | keep the uncut value | c |
| UR-034 | `BruteMoveCon::OnFootstep` (4300A0) | The shaking caused by a brute's steps grows again beyond 3000 units, since the strength becomes negative. | stop at 0 | c |

**Spells and potions**

| Id | Where | What | Repair | C |
|---|---|---|---|---|
| UR-035 | `SpellInvis::Run` (63EB10), `SpellInvis::RestoreAfterMapChange` (63ECB0) | Invisibility **replaces** all marks of the caster by one, instead of adding it. "Invulnerable" and others are lost. | add the bit | c |
| UR-036 | `FireRingWatcher::Run` (63F320) | Ring of Fire: the loop over the lights lowers the number of creatures. Some in the ring are not burned. | lower the right counter | c |
| UR-037 | `SpellInferno::Run` (6476B0), `SpellInferno::SpellInferno` (647350) | Inferno: with nobody near, all four waves pass within a few frames and the mana is lost. The time to the first wave is never set. | wait in this case too; set the timer | c |
| UR-038 | `StaticFlameThrower::Run` (64BA30) | Static flame thrower: a flame with a new damage roll in every frame. | add a timer | l |
| UR-039 | `SpellFog::Save` (64FDC0), `SpellFog::Load` (64FDE0) | Fog does not save the old storm. After loading, the end of the spell moves the storm to a chance place. | save the fields | c |
| UR-040 | `SpellFog::Run` (64FE90) | Fog cast from an item has no time limit; all other lasting spells have one. | add one | p |
| UR-041 | `SpellCrystalBarrier::CanCastAt` (640690) | Crystal Barrier: the first barrier or creature found decides if the place is free; others are not looked at. | test all | c |
| UR-042 | `SpellManager::FindSpellNode` (5F0060) | The marks "caster fits" and "target fits" stay set from one spell to the next in the list. Spells of two creatures can be mixed up. | clear them for each entry | c |
| UR-043 | `SpellCharm::~SpellCharm` (64C720) | A second Charm on the same creature: the end of the first frees it although the second still works. | test who charms | l |
| UR-044 | `SpellLightningStorm::Run` (646E60), `SpellAcidRain::Run` (648070), `SpellFlameThrower::~SpellFlameThrower` (64B590) | Lightning Storm, Searing Rain and Bolt of Flame use a target or process without testing if it still exists. A crash is possible if it vanishes at that moment. | test first | l |
| UR-045 | `SpellCreateReagents::ChooseReagent` (6508D0) | Create Reagents: the ground texture is an index into 58 entries without a limit. Other textures read what follows. | test the limit | c |
| UR-046 | `CreeperGrowProcess::Run` (4421F0) | The creeper plant grows in about 1 s instead of 24 s. | move the start time on | c |

**Doors, traps, items**

| Id | Where | What | Repair | C |
|---|---|---|---|---|
| UR-047 | `GameObject::CanTakeItem` (4C0F60) | Containers without an entry in the table of limits get -1 from `Container_GetItemLimit` (4401D0), but the test asks for at least 1. Boxes and chests (types 0x24E, 0x4C5, 0x75F) refuse everything; only the bag (9 places), the Avatar (20) and type 0xB9 (0) have an entry. -1 may have meant "no limit", or chests were not to be filled. | treat -1 as no limit, if wanted | p |
| UR-048 | `LeverAnimationProcess::Run` (632940) | Levers: the turn per frame is cut to whole degrees twice. At 100 to 200 frames per second a lever sticks at 2 degrees in one direction; above that it does not move and its script never runs. Hidden by the frame clock ([section 3](#3-limits)). | keep the angle as a fraction | c |
| UR-049 | `StoneBlockProcess::Init` (633D30) | A stone block with order 2 and no marker near returns before its speed and goal are set and sinks. Needs such a block on the map. | set defaults first | l |
| UR-050 | `BlowItems::Run` (643C80) | Blowing items: 128 places without a limit test. With a certain marker near, the process never ends and runs a script in each frame. | limit; end the process | l |
| UR-051 | `AttracterRepellerProcess::Run` (634520) | The attractor pulls every second frame instead of every 100 ms. | use the timer | c |
| UR-052 | `Usecode_UseBellows` (655F40), `AnimateBellowsProcess::Run` (655F30) | Bellows: the mark "in use" is never cleared, so they work once; and nothing moves. | clear the mark | c |
| UR-053 | `MoongateInputProcessor::Run` (65BB90) | The moongate process waits for ever if there is no gate within 1280 units. | end it | p |
| UR-054 | `HangingItem_DefaultTurn` (5E8550), `HangingItem::Run` (5E7520) | Herbs in the wind: the turning period is "0 to 10 **minus** 9". In 1 of 11 cases it is 0, and the rotation becomes 0 / 0: the herb can vanish when it is pushed. | plus 9 | l |
| UR-055 | `Usecode_UseFlour` (5EAFB0), `Usecode_EatPoisonedFood` (5E8DD0) | A used flour sack and poisoned bread are not used up. For the bread this may be intended. | delete the item | c |
| UR-056 | `SummonPyrosRitual::Run` (65F410) | Summon Pyros: skull, ash, silk and blackrock normally remain. | delete them before the wait | c |
| UR-057 | `AbsItemMover::Run` (54B3C0) | Platforms that move by steps make one step less than ordered. | end at 0 | c |

**Scripts, conversations, shops**

| Id | Where | What | Repair | C |
|---|---|---|---|---|
| UR-058 | `Trigger_SendToObject` (5510A0) | "Pick N of many at random" replaces with chance N / (N + 1) instead of N / k. The last things found are strongly preferred; for N = 1 the last wins in half of all cases. | use the number seen so far | c |
| UR-059 | `ObjectStore::FindContainedByClassThenType` (4CE410) | "Has this item with this link number" looks at the link only on the first level. Inside a bag any item of the type counts. | compare inside too | c |
| UR-060 | `VassgralemConversationProcess::Run` (6981C0) | Vassgralem: a flag number was written as the next state (0x162). The talk ends, and the greeting comes each time. | set the flag, use a valid state | c |
| UR-061 | `OrsonConversationProcess::Run` (6EC4E0), `TysonConversationProcess::Run` (6E5000) | Orson's warning (flag 52) and the first meeting with Tyson (flag 756) are locked behind their own flag. | turn the test round | c |
| UR-062 | `PegLegJoeConversationProcess::Run` (6B8620) | Peg Leg Joe takes no gold for a donation but gives the mana. The penalty for a lie counts item type 1 instead of gold. | take the gold; type 0x38C | c |
| UR-063 | `LorenceConversationProcess::Run` (6B4410), `JamesConversationProcess::Run` (69E420) | Shop data: the Sextant line has a quote mark instead of `$`. The reader (`BookGump::BuildSellPage` (42D2A0)) runs into the next line: 30 instead of 49 gold, and no cannonballs can be sold. | correct the text | c |
| UR-064 | `PhillipaConversationProcess::Run` (6BFB10) | Shop data: Phillipa's "Cure Potion" is type 833, the black potion. Who buys a cure gets no cure. | correct the number | c |
| UR-065 | `GrondConversationProcess::Run` (667C00) | Shop data: Grond pays 0 for a Silver & Gold Bracelet. | set a price | c |

**Program, window, sound, picture**

| Id | Where | What | Repair | C |
|---|---|---|---|---|
| UR-066 | `SaveGame::SaveToSlot` (51D250) | Saving deletes the old file before the new one gets its name. If renaming fails, the slot is gone (the data is still in the .tmp file). Good: a write error before that keeps the old save. | rename the old one first | l |
| UR-067 | `SaveGame::LoadWorld` (51EFA0) | A save of another version is not loaded, but no error is reported. An unknown process ends the program. | report the error | c |
| UR-068 | `DirectX6Rasterizer::CreateDevice` (592A10), `DirectX6Rasterizer::CreatePrimarySurface` (5931B0), `DirectX7Rasterizer::CreatePrimarySurface` (59CE10) | If the graphics device or front buffer cannot be made, the error function releases DirectDraw, and the next line uses it for a second try. The fallback always crashes. | try the fallback first, report after | c |
| UR-069 | `DirectX6Rasterizer::Wake` (58CD30), `DirectX7Rasterizer::Wake` (5975F0) | Coming back with Alt+Tab: a failed reopening of DirectDraw is ignored and the null pointer used. | test and wait | l |
| UR-070 | `DirectX7Rasterizer::EmitTriangle` (5989E0), `DirectX6Rasterizer::EmitTriangle` (58F1C0), `GlideRasterizer::EmitTriangle` (5A0840) | Translucent polygons are counted twice, once when the place is taken and once when queued. Only half of the pool (25,000 points in DirectX) is usable; water, smoke or glass can be missing in very full scenes. | count once | c |
| UR-071 | `SoundBuffer::SetPaused` (5337B0) | Pausing a sound that is already paused starts it again. Two pauses in a row (`SoundManager::SetPaused` (5350C0)) let the sounds play. | look at the argument | c |
| UR-073 | `LightManager::LightMeshUniform` (4DB2C0) | Cheap lighting: the light is multiplied with the colour of each face in turn and never reset. Faces get darker along the list. | start anew for each face | c |
| UR-074 | `ActivitySitInChair::Perform` (40A980), `ActivitySleepInBed::Perform` (40B310), `ActivityLeanOnWall::OnMoveFailed` (405560), `ActivityWalkToMarker::Perform` (40C5B0) | Sitting, sleeping, leaning, walking: if the chair, bed or marker is gone, the null object is used. A crash is possible. | end the activity | l |
| UR-075 | `CameraMove::OrbitObject` (547D60), `CameraMove::SpiralAway` (5484F0) | Camera moves around an object use it before the test if it exists. | test first | l |
| UR-076 | `AI_Zhah::ThrowEgg` (4A2740) | Zhah uses the held egg before the test. | test first | l |
| UR-077 | `GumpDispatcher::DropEventsForGump` (5C4320) | When a window closes, its waiting events should go. The loop tests only the oldest event, so a later one can reach deleted memory. | test each entry | l |
| UR-078 | `ProcessTable_RunAll` (5DD540) | If a process that waits for another is ended directly, the entry before the process table is used. No caller that does this was found. | test for -1 | p |

### 5.4 Low

One line each. ✓ = checked again for this review.

**Can be seen, but small**

| Id | Where | ✓ | What |
|---|---|---|---|
| UR-079 | `NpcManager::Load` (4F5AF0) | ✓ | a saved creature outside the area is not skipped; saving never writes one |
| UR-080 | `SpellManager::BuildSpellTable` (5ECE90) | ✓ | spells 40 to 44 (rituals) stand in the wrong order, so each has the data of another |
| UR-081 | `DrinkPotionProcess::DrinkPotionProcess` (62C4A0) | ✓ | the drinking animation is worked out and then switched off |
| UR-082 | `Usecode_UseAlchemyLab` (62D680) |  | an empty flask without reagents becomes a green potion; of two flasks only one changes |
| UR-083 | `CreeperGrowProcess::Load` (442150) | ✓ | loading writes instead of reads, see [UR-003](#ur-003); harmless, window of one second |
| UR-084 | `AI_Demon::UpdateFadeIn` (448BF0) | ✓ | a demon fades in too fast above 250 frames per second |
| UR-085 | `AI_Base::NoticeEnemies` (43EAB0) | ✓ | if the best enemy is not visible, no other is tried in that frame |
| UR-086 | `Area::SpawnRandomObject` (413660) | ✓ | spawn chance is one per cent higher than written; 0 still spawns |
| UR-087 | `ActivityGesture::Terminate` (4093D0) | ✓ | a tool can stay in the hand after a gesture; the call to remove it is missing |
| UR-088 | `NpcManager::IsStandingOnNpc` (4F7610) | ✓ | "stands on another creature" measures its own body each time |
| UR-089 | `UAAnimCon::StopAnimation` (559260) | ✓ | blending over to another animation always takes the time of one fixed slot |
| UR-090 | `UAMovementCon::ExecuteJump` (57F310) | ✓ | a jump blocked at the very start does not call the "done" function |
| UR-091 | `Weather::UpdateSunlight` (5B9F90) | ✓ | one value of the sun light is mixed wrongly between fair weather and storm |
| UR-092 | `ItemGump::MoveToGumpUnderMouse` (5CD750) | ✓ | a dragged item jumps for a moment over another window (y taken off x) |
| UR-093 | `ContainerGump::Open` (5C95A0) | ✓ | a window left partly outside the screen opens at the mirrored place |
| UR-094 | `FloatingItem::FloatingItem` (54C440) | ✓ | all floating things bob in step: the random start is 0 to 1 instead of 0 to 3000 ms |
| UR-095 | `LightManager::SortLights` (4DBAD0) | ✓ | lights are sorted by one step per frame |
| UR-096 | `UAMovementCon::SetStrideForAnimation` (582CA0) | ✓ | one animation has a stride of 2507 units, others 25 to 201; probably a typing error |
| UR-097 | `Usecode_TouchForceField` (6354A0) |  | linked force fields run the script for entering when the contact ends |
| UR-098 | `AnimateWindmill::Run` (63A830) |  | the windmill head turns per frame |
| UR-099 | `Light::UpdateFlicker` (4D61C0) |  | flickering lights light all models near them again in every frame |
| UR-100 | `AvatarMovementCon::StopMoving` (4196B0) |  | "not the same gesture twice" compares with a chance value |
| UR-101 | `SpellTeleport::Run` (649350) |  | a refused Teleport probably costs mana |
| UR-102 | `SpellFreeze::Run` (64DD60) |  | a creature stays frozen if Freeze is ended from outside |
| UR-103 | `SpellFullHeal::SpellFullHeal` (64BCF0) |  | the timer of Full Heal is not saved |
| UR-104 | `SoundTemplate::PickRandomSound` (531D60) |  | sounds that all have weight 0 give a random number; data not checked |
| UR-105 | `RupertConversationProcess::Run` (6AFDE0) |  | the Blackrock Sword that needs a night is ready at once: the test asks "hour not 0" |
| UR-106 | `MathisConversationProcess::Run` (67E150), `SionaConversationProcess::Run` (6E65A0) |  | the question for the name is offered only when the name is known |
| UR-107 | `AlgarConversationProcess::Run` (6D4CF0), `KilliganConversationProcess::Run` (6F94C0), `CiaraConversationProcess::Run` (6902E0), `SgtLambertConversationProcess::Run` (6A7660), `GenericWrongGuardConversationProcess::Run` (68A7F0), `BjornConversationProcess::Run` (6E21B0) |  | lines behind flags that nothing sets |
| UR-108 | `BaneConversationProcess::Run` (66C170), `AltaraConversationProcess::Run` (70B7E0) |  | change of mana without "only once" |

**Only with damaged or changed files, or when memory or tables are full**

| Id | Where | ✓ | What |
|---|---|---|---|
| UR-109 | `BookSavePicture::Draw` (41FA30) | ✓ | the picture pointer of a damaged save is not set before it is tested |
| UR-110 | `FlxFile::OpenArchive` (5DEF00) |  | version, count and checksum of an archive are not tested |
| UR-111 | `HighwayManager::Load` (4B6CF0) |  | the number of travellers in a save is not limited to 64 |
| UR-112 | `Process::Load` (5858B0), `ProcessTable_ReAdd` (5DD700) |  | object counts and process numbers in a save are used unchecked |
| UR-113 | `Process::AddObject` (585660) | ✓ | an 11th object of one process overwrites its own counter |
| UR-114 | `Weather::AddDarknessSource` (5BC840) | ✓ | a 101st darkness source overwrites the fields behind the list |
| UR-115 | `ConversationProcess::RequestParticipant` (618BA0), `ReplyList::BuildArrays` (6162F0) |  | 8 waiting speakers and 32 answers without a limit |
| UR-116 | `ObjectStore::RelocateObject` (4C7540) | ✓ | when the 12 MB of a map are used up, the null record is written to |
| UR-117 | `ObjectHandle::PlaceNearPoint` (4C49B0) |  | the search for a free place has no end |
| UR-118 | `ProcessTable_Register` (5DD6B0) |  | above 5000 processes a new one silently never runs |
| UR-119 | `KeyCommandList::LoadKeymap` (4D25E0), `Key_ParseName` (4D3C30) |  | lines and key names in the key file are not limited |
| UR-120 | `WinMain` (4DEEC0), `Options::BuildPaths` (4FB670) |  | command line and program path are copied into 260 bytes |
| UR-121 | `NpcObjectTable::NpcObjectTable` (4F1F30) |  | an unreadable creature file is reported as a success |
| UR-122 | `SoundManager::GetDistanceVolume` (53A6F0) |  | option Falloff2D = 10 divides by zero |
| UR-123 | `Rasterizer::SetMaterial` (585C90) |  | above 1024 materials, or 256 translucent ones, faces get the texture used before |
| UR-124 | `Poof::Run` (50B0B0) |  | below 15 frames per second particle effects run slower |
| UR-125 | `HandleTable_AddReference` (4C39B0) |  | too many nearby items end the game with a message |
| UR-126 | `ActiveChunk::SetDetailLevel` (52B770) |  | the replacement for a mesh that cannot be built can itself be missing when memory is full |
| UR-127 | `AI_MagicDart::AI_MagicDart` (4DE170) |  | spell clocks in `float` lose precision after hours of Windows running |
| UR-128 | `SoundManager::UpdateMusic` (536970) |  | a message box in each frame after 49.7 days of Windows running |
| UR-129 | `BitmapFlx::AllocateMemoryBitmap` (41DE40) |  | the search for a free picture number does not see the end of its table |
| UR-130 | `GlideRasterizer::Initialize` (59F4D0) | ✓ | Glide without its DLL crashes; it is the built-in default, but not the shipped one |
| UR-131 | `PathGrid::PathGrid` (503F70) |  | a walk to the own place divides by zero |

**Wrong in the code, without a visible effect found**

| Id | Where | ✓ | What |
|---|---|---|---|
| UR-132 | `LightManager::RemoveLightOfObjectByColor` (4D6E40) | ✓ | directional lights are compared with the colour left over from the first loop |
| UR-133 | `RigidBody::AddContactsWith` (4EE1E0) | ✓ | the edge before the second corner of a triangle is the wrong one |
| UR-134 | `Triangle_Intersects` (56C4F0) |  | the cut point on an edge is always its start |
| UR-135 | `DirectX6TextureCache::InvalidateBitmap` (5AAA50) | ✓ | the old front of a spare list gets no back link; textures leak |
| UR-136 | `AfterImageTrail::Update` (4BD410) | ✓ | removing the first image of a trail drops the whole list |
| UR-137 | `GameObject::FindReachablePosition` (4BFC80) | ✓ | the goal is overwritten with the start before the way is computed |
| UR-138 | `BitmapFlx::LoadMipLevels` (41D9E0) | ✓ | for pictures in memory the number is used without taking off 8000 |
| UR-139 | `InitGlobal_VectorSmallestPositive` (5B34C0) |  | "smallest number" is the smallest **positive** one |
| UR-140 | `TextPaginator::LayoutLine` (5C6B10) | ✓ | a page with several columns would skip every second one |
| UR-141 | `TextPaginator::AddStep` (5C6520) |  | undo sizes are added twice and taken off once |
| UR-142 | `ListBox::SetSelection` (5D32C0) | ✓ | a wrong line number is set to -1 and then stored all the same |
| UR-143 | `BindRitual::CheckIngredients` (65DFC0) | ✓ | without a scroll the spell number of a binding is a chance value; 5 candles are needed too |
| UR-144 | `Spit_StartTurning` (6553D0) | ✓ | two values are not set when no spit part, or several, are found |
| UR-145 | `GumpDispatcher::PushEvent` (5C3680) |  | with 32 waiting events the ring counts as empty |
| UR-146 | `Matrix34::Invert` (4E2F40) |  | a matrix without inverse is not noticed |
| UR-147 | `LightManager::Save` (4DC570) |  | one light setting is saved twice |
| UR-148 | `InvulnerabilityProcess::InvulnerabilityProcess` (63AD90) |  | processes that are not saved share type 0, so the search for the running potion can find another |

**Added on 2026-12-24**

| Id | Where | ✓ | What |
|---|---|---|---|
| <a id="ur-157"></a>UR-157 | `Game_RecenterView` (49C990), `ConversationProcess::LeaveConversationMode` (61DBE0) | ✓ | closing the program during a conversation crashes: the interface is deleted before the conversation, which then still uses it. Seen in the running original |
| UR-158 | `Combat_GetHitReactionAnim` (414360), `Combat_GetKnockbackAnim` (414390) | ✓ | only 28 of the 32 rows of each table are searched; the four for a light in the hand are never found |
| <a id="ur-159"></a>UR-159 | `ConversationProcess::GiveItemQuantity` (61A920) | ✓ | for everything but gold it only adds to an item that the person already carries, else it does nothing and says nothing. Lydia's three apples ("take some food before you go", state 6) reach only an Avatar who has an apple already. The same call hands potions and Serpentwyne to Alara, Flann and Hayley. Seen in the clang build for the Avatar |
| <a id="ur-160"></a>UR-160 | `RigidBody::MoveTo` (4ECCC0), `RigidBody::Update` (4ED440) | ✓ | a step shorter than 1.41 units counts as rest: the speed is halved, and after 2 s the body is given up. So at a high frame rate nothing starts to fall: from about 40 pictures a second in 1.19f, from about 330 in the GOG version, whose physics clock runs ten times as fast. The rune and the relic of a cleansed shrine then hang in the sky (all eight shrines), and without these relics the barrier before Terfin stays. Seen in the running original, 2026-12-26. Repair: collect the time until 33 ms are together |
| <a id="ur-161"></a>UR-161 | `Trigger_ConcealObject` (54F350), called by `FadeItem::Terminate` (54D210) and `ScaleItem::Terminate` (54DA50) | ✓ | leaving the map while a thing vanishes (2 to 4 s) crashes if a sound belongs to it that lasts longer than the fading: the map change ends the fading, and this starts a `DelayConcealDestroy` to wait for the sound; its `Process::AddObject` needs the current object store (8515E8), which is 0 by then (signal at 4C924C). Without a sound the thing is hidden at once and nothing happens. Seen in the running original, 2026-12-26. **Corrected** by the switch `fade-on-leaving` (protect): do not wait for the sound when the map is being left; the thing is hidden or deleted as meant |
| <a id="ur-162"></a>UR-162 | `Spell_OnCastAnimEnd` (5EC650) and seven more copies of the test "is this process a spell" | ✓ | the test takes the types 0x6A to 0x9A for spells, but the last three are helpers of spells: 0x98 `BlowItems` (Gust), 0x99 `FadeArmorProcess` (Infernal Armor), 0x9A `FireRingWatcher` (Ring of Fire). Their tables have 21 functions, those of spells 25. If a helper gets the process number of a spell that has just ended, the end of the casting animation calls slot 058, behind the end of the table: with Gust a jump to a number that is no code, with the other two a destructor of another class (4C3BA6). Seen in the duel of Lord British and Blackthorn in the Abyss, which the story needs: one run of the original, the same in three exact repeats, and once in our build; two runs with other timing went well. Gust and Infernal Armor: shown by a call only. **Corrected** by the switch `spell-watcher` (protect): the range ends at 0x97 |
| <a id="ur-163"></a>UR-163 | `CameraMove::Save` (546940), `CameraMove::Load` (546C40) | ✓ | the last fields of a camera flight, among them the state of the interface to go back to (B0, B4, B8), are saved as zeros and thrown away when loading; the constructor for loading does not set them either. After loading a save made during a flight they hold what was in the memory. If B0 is not 0, the end of the flight sets the interface to a state that does not exist: crash at 5AE756. If it is 0, the interface stays hidden, because its own save says "hidden". Seen in the running original, 2026-12-26. The saves were made by a call; whether the player can save during a flight was not tried. **Corrected** by the switch `camera-save` (protect): the state goes into three spare numbers of the save, which the original reads and ignores; for older saves the normal state is taken |
| <a id="ur-164"></a>UR-164 | `ObjectStore::FindSlot` (4CD220), reached from `Poof_DeleteAllEffects` (50B7A0) | ✓ | closing the window while a summoned demon is there crashes: the things of the map are deleted before their effects, and an effect that is stopped then looks for the thing its sound belongs to. Nothing is lost, because the game is ending anyway. Seen in the running original (signal at 4CD22C) and in our build, 2026-12-26; the way there was read from our build. Not corrected |
| <a id="ur-165"></a>UR-165 | `SaveGame::LoadFromSlot` (51DD50) | ✓ | "New Game" in the journal does not begin anew. If the game that is open is on Earth, map 14 is not loaded again: what was taken from the house stays away, so there are no clothes, no journal and no gold key. From any map the records of the people stay as they were: 119 of 352 differ from those of a first start. Seen in the running original, 2026-12-27; from a game in Britannia the things in the house are there. Corrected: the program starts itself again |
| <a id="ur-166"></a>UR-166 | `TurnToAngleProcess::Run` (4B5290) | ✓ | somebody who leaves the loaded area while still turning (a conversation stops them in the middle of it, for example) leaves the turn behind; it knows them by number only. If a thing that cannot move gets the number in the same moment, the turn asks for its movement control, gets 0 and reads at E8: crash at 4B5322. `Terminate` tests for 0, `Run` does not. Seen in our build in a conversation with Lucy, 2026-12-27: a ninja came, turned, and a stone circle got the number 508. The original did not crash in 44 runs of that conversation with small changes; ours crashed only on one path of events. With the number given away by hand both crash at the same instruction. **Corrected** by the switch `lost-turn` (protect): the turn ends |

**Unused code**

| Id | Where | ✓ | What |
|---|---|---|---|
| UR-149 | `Random_FloatRange` (4E1B80), `Physics_PushArea` (6232B0) |  | random number between two limits takes the lower one off instead of adding it |
| UR-150 | `D3DMath_QuaternionSlerp` (445600), `D3DMath_QuaternionMultiply` (445520) |  | two quaternion functions with wrong signs |
| UR-151 | `CharacterFile_SaveGoldAndArrows` (555760) |  | the export writes the gold as the number of arrows |
| UR-152 | `SystemPalette::SystemPalette` (5E3CD0), `ShapeAnimation::NextFrame` (5E5890) |  | palette read twice too far; an animation mode that never gets past picture 1 |
| UR-153 | `ElementInstance::GetReach` (5A6E00) |  | the first mesh reference is overwritten |
| UR-154 | `BeeLinePathFind::Save` (4B4220), `BeeLinePathFind::Load` (4B4400), `WaitToHurl::Save` (4B37D0) | ✓ | save and load do not fit together; no shipped way creates these processes |
| UR-155 | `UseKeyProcess::Run` (63D2E0) |  | locking one half of a double door unlocks the other |
| UR-156 | `UAAnimCon::Attach` (558020) |  | a test with two limits exchanged can never be true |

## 6. Systematic causes

Most findings come from a few habits. Whoever repairs or ports the program should search for the habit, not only for the single place.

**Counted per frame instead of by time.** Drowning ([UR-008](#ur-008)), Static Flame Thrower and the ice hound ([UR-009](#ur-009)), the attractor, the windmill head, mesh cache ages, lights sorted one step per frame. A second form cuts the step of one frame to a whole number, so the result depends on the frame rate: the lever, the Death spell, the demon's fade-in, mana costs.

**A start time that never moves on.** The elapsed time is added or taken off again in every frame: ice hound ([UR-009](#ur-009)), creeper plant, wolves and dogs. The same slip in three separate classes.

**Degrees mixed with radians.** A random turn in degrees is added to a heading in radians and the sum is converted: chicken, dragonfly, swan. The aim test of the Avatar passes 45 to a function that expects radians. The effect is always the same: the old direction almost vanishes, or the test always passes.

**Two scales for one value.** Evening is 1700 for the writers of the conversations and 17 for the clock ([UR-014](#ur-014)); the vampire bat compares a ratio with 25 instead of 0.25; the sea monster compares a squared distance with a plain one ([section 5.3](#53-medium), UR-032).

**Too small a number type.** Damage is cut to a signed byte *before* the test "more than 255": explosions ([UR-010](#ur-010)), spikes, fire traps, fire missiles. The test can never be true.

**Save and load that do not mirror each other.** A load function that writes (poison edge [UR-003](#ur-003), creeper), a load that runs the start code ([UR-001](#ur-001)), fields that nobody saves (damage multipliers [UR-006](#ur-006), Liche, giant rat, Fog, effects). Process type 0 is not saved at all: a state set by such a process stays without the process that ends it.

**Missing tests for a null object.** The table of object references gives a null object for a thing that has been deleted. Many processes use the object of the next step without asking: sitting and sleeping, camera moves, storms. In several places the test exists, but after the first use.

**Missing limits.** Lists on the stack or in the object are filled without a count test, and numbers from files and saved games are used as an index. The shipped data stays within the limits; changed data or damaged saves do not.

**Off by one.** Movers end one step early, the last free creature record is never used, chances are one per cent too high, `rand()` divided by 32767 gives one value too many.

**Values that were never set.** The Death spell ([UR-013](#ur-013)), the second half of a door, Inferno, Summon Daemon, spit, animation numbers. They work or fail by what was in memory before.

**Results that nobody reads.** Writing the map ([UR-017](#ur-017)), loading a wrong version, waking the graphics device, opening files. The error is noticed at the lower level and lost on the way up.

## 7. Checked and dropped

These claims did not hold, or not as they were written:

| Claim | Why it was dropped or changed |
|---|---|
| The winged gargoyle strikes without damage on the ground (`AI_WingedGargoyle::StartAttack` (4A3BD0)) | Its update always takes it into the air when it fights, so the blow never happens. |
| Opening a menu below 640 pixels width divides by zero (`Bitmap_ScaleDown16` (563860)) | 640 x 480 is the smallest size the window accepts. |
| A long script overruns its buffer (`Trigger_RunScript` (54F850)) | The longest shipped script has 318 of 510 bytes. |
| A game saved while poisoned never loads (`PoisonCamCon::Load` (507DA0)) | Usually it does; see [UR-003](#ur-003) for what really happens. |
| A game saved while a creeper plant grows loses its place in the file (`CreeperGrowProcess::Load` (442150)) | Same as above; the window is about one second. |
| Without an options entry the game starts Glide and crashes (`GlideRasterizer::Initialize` (59F4D0)) | The shipped options file names DirectX 7. Kept as low. |
| A saved creature outside the area shifts the whole file | Saving writes only the creatures of the loaded area. Kept as low. |
| Faults above 200 or 250 frames per second hit every fast computer | The clock limits the frame rate, see [section 3](#3-limits). |
| The chest left by a mimic vanishes after 30 s; resting heals only on one map | The code does this, but it looks like design. |
| Zooming in has no limit (`KeyCommand_ZoomIn` (433690)), once UR-072 | The function that sets the angle of view, `Camera::SetFieldOfView` (55EC20), keeps it between 20 and 160 degrees. |

## 8. Fragile spots of the reconstruction

This section is about the recovered source, not about the original. It compiles to the same machine code, but matching bytes do not prove that the original text looked like this. The places below were shaped to please the compiler, or their meaning is not certain.

### 8.1 Places that were shaped for the compiler

* **The one open function**, unnamed (4F3CE0): 3 of its 114 instructions differ. It behaves the same (tested with many inputs). It is called when a creature gets its record and when a traveller is placed on a road. In the finished program the original bytes are used.
* **Two marked devices** (`// device:`), both in `Trigger_RunScript` (54F850): a test whose two arms do the same, and one with two equal exits. They change no behaviour and may be simplified as soon as matching no longer matters.
* **A stand-in block** `if (0)` in `Usecode_TouchMoongate` (6336A0): the original had code there that the compiler threw away. What it was is unknown.
* **Volatile**: about 70 places in about 50 files. Few are real. One that is: the record of the mesh loader, `MeshResource::Load` (4E3870), which a background thread shares. Most others only force a second read and should go in a cleaned version; the shared record must keep its protection, in a modern program by proper synchronisation and not by `volatile`.
* **Padding declarations**: about 80 files carry 50 or more unused type definitions, some more than 60,000. The old compiler picks registers partly by the number of names it has seen. They mean nothing. Adding a declaration to a shared header can break the match of such a file, though not its behaviour.
* **Macros and odd local blocks**, orders of declarations, inline twins of one function: chosen for register or frame layout. Examples: `LightManager::LightMeshUniform` (4DB2C0), `UAMovementCon::MoveToFacing` (57B9D0), `GumpDispatcher::RunModal` (5C4280), `UAMovementCon::ExecuteClimb` (57EF00).
* **Compiler options.** Not all files were built alike. The user interface library (5C5000 to 5D5640) and two groups of file and stream functions need `/Oa`, "assume no aliasing"; about 110 files are marked so. A few need other options, and the flags are part of the source.

### 8.2 Things that are written twice

* **Many private copies of one type.** Vectors, object references, records of creatures and window classes are declared again and again under names with an address at the end. A correction in one copy does not reach the others. Uniting them is the first step for any port.
* **Twin functions.** Inline functions of the original also exist as separate copies, and some exist three times (the terrain functions 4E0210 to 4E0FF0). A change must be made in all of them. The conversation code has a whole set: `ConversationAnimationProcess::StartNextQueued` (616710), `Conversation_GetEyeHeight` (61CAC0), `ConversationProcess::CloseBarksOfParticipants` (61DD70) and others.
* **Hand patches.** Four functions of the edition sold today were changed after compilation: `GameCursor::Draw` (4E8800), `MovieWindow::Start` (5848F0), `DirectX7Rasterizer::SetDisplayMode` (599910), `GumpDispatcher::OnWindowMessage` (5C3B20). The reconstruction follows the clean 1.19f; the later changes are a separate layer.

### 8.3 Known by behaviour or by inference only

* Meanings of fields and flags come from their use. Flag 0x20 of a creature record is read as "dead" from two places; one older note says otherwise.
* The 16 numbers at +17C of a creature are set by the constructor of a 4 x 4 matrix (`AI_Base::AI_Base` (43BFF0)). They may be something else.
* Some values look uninitialised in the gazer code, `AI_Gazer::OnHit` (4A58B0) and `AI_Gazer::OnEffectEvent` (4A6270). The original may have had a different control flow there.
* 30 functions are written as assembly or contain long assembly parts, mostly software picture copying (5182F0 to 51B940 and 5E1730 to 5E3480) and `Surface::DrawSprite` (5E20E0). They were accepted as assembly after a separate review.

### 8.4 What a port or a modern compiler must watch

* **Reads of values that were never set.** A new compiler gives other leftovers, or removes the test altogether. Those that matter in play: `SpellDeath::SpellDeath` (63DA70) (Death), `AutomaticDoorTimer::Run` (63CC30) (double doors), `PoisonCamCon::Load` (507DA0) (elapsed time), `SpellInferno::SpellInferno` (647350) (Inferno), `SpellSummonDeamon::SpellSummonDeamon` (649890) (Summon Daemon), `SpellFullHeal::SpellFullHeal` (64BCF0) (Full Heal after loading), `AI_WingedGargoyle::OnHit` (4A3450) (gargoyle flinch), `BookSavePicture::Draw` (41FA30) (picture of a saved game), `Spit_StartTurning` (6553D0) (spit), `WeaponTrail::EnableFadeOut` (4E7C90) (weapon trail), `UAMovementCon::StartClimbAnimation` (5836C0) and `UAMovementCon::StartJumpAnimation` (583870) (jump and climb). Others in rare or unused code: `CharacterFile_SaveGoldAndArrows` (555760), `ListBox::OnKey` (5D3030), `AI_Wolf::OnHit` (5BFCA0), `SpellManager::ConsumeScrollInUse` (5F0900), `Door_GetCurrentAngle` (63B360). Give each a fixed value.
* **The poison edge must be repaired in a port.** `PoisonCamCon::Load` (507DA0) works most of the time only because the old C library accepts a write to a file opened for reading. Another library reports an error, and then *every* such saved game fails.
* **Calls on a null object.** The old compiler calls a method of a null object without trouble as long as the method does not touch it, and a few functions test `this` for null. A modern compiler may delete such tests.
* **Return values that nobody declared.** 28 functions are declared without a result, or with a shorter one, while a caller elsewhere uses the full register. It worked because the right value happened to be left in `eax`, for example in `EffectDef_Create` (512640). A modern compiler leaves something else there, and the game crashes. Found by comparing all declarations with the definitions, then repaired in the modern build.
* **Arguments of two sizes.** `FadeOutItem_Start` (4B2A20) takes an `int`, but 23 callers declare a `short`. The old compiler filled the whole register all the same. With a modern one the special value -1 is not recognised, and dead creatures fade out wrongly. It is the only function where this matters.
* **Arrays of objects with a virtual destructor.** The old compiler frees them through the table of the first object, others do not. Three places depend on it.
* **Memory that is expected to be zero.** Loading a saved game reads fields that were never set. It works because Windows hands out empty memory at first.
* **Memory layout is part of the file format.** Objects, creature records and processes are written as blocks of memory: 32-bit pointers and `long`, the packing of Visual C++ 5, bit fields from the lowest bit. Handles and pointers are also stored in integers. A 64-bit build needs explicit read and write functions.
* **Table neighbours.** Where an index leaves its table, the original reads a certain neighbour. A new linker places another one there. See the entries on limits in [5.4](#54-low).
* **Order of evaluation.** Several arguments of one call draw random numbers or change counters. The order is that of Visual C++ 5; the standard does not fix it. Two builds then give different random sequences.
* **Floating point.** The code uses the x87 unit: intermediate results are longer than `float`, a value is shortened only when it is stored, and conversion to whole numbers cuts through the control word. DirectX can also switch the unit to single precision. With SSE, comparisons at a limit and the cut to whole numbers (levers, damage) can come out differently.
* **Not-a-number.** Divisions 0 / 0 do happen (`HangingItem::Run` (5E7520), `PathGrid::PathGrid` (503F70)). What a comparison does with the result depends on the exact x87 code; other compilers, and above all fast-math options, may take the other branch.
* **No-aliasing code.** What was built with `/Oa` promises that pointers do not overlap. The rest makes no promise: the source reads floats as integers and the reverse, so strict aliasing must be off.
* **Time.** Remove the limit of the frame clock and the per-frame faults of [section 6](#6-systematic-causes) appear at once. Either keep a limit of 60 frames per second or repair them first; the lever (`LeverAnimationProcess::Run` (632940)) stops working at 100 to 200 frames per second in one direction and above that in both.
* **Allocation pairs.** Arrays made with `new[]` are freed with plain `delete` in places (`LightManager::LightMeshAccurate` (4DBC40), `NodeNameRegistry::Parse` (51BC30)). A checking library stops there.
* **Signed characters.** `char` is signed, and some results depend on it (`Explosion_Apply` (6234E0), `Usecode_TouchFireball` (659A30)). Build with signed `char`, or repair the casts.

## 9. Recommendations

<a id="corrected-by-switches"></a>
**Corrected by switches.** Our clang build (see the [Linux port](LINUX_PORT.md)) can correct these faults, each on its own, in a menu in the running game. Every switch was tried off (the fault shows) and on (it is gone).

| Group | Without a setting | Findings |
|---|---|---|
| Crashes and lost saved games | on | UR-001, UR-002, UR-003, UR-017, UR-157, UR-161, UR-162, UR-163, UR-165, UR-166 |
| Clearly not intended | off | UR-005, UR-006, UR-007, UR-012, UR-015, UR-160 |
| Changes how hard the game is | off | UR-004, UR-008, UR-009 |

The list below was written before that, for anybody who repairs the program.

1. **Protect saved games first**: [UR-001](#ur-001), [UR-003](#ur-003), [UR-002](#ur-002), [UR-017](#ur-017). All four are small changes. For players of the original: do not save while silver serpent venom works, and better not while poisoned.
2. **Then the one-line repairs with a large effect**: side of a hit ([UR-004](#ur-004)), the Mage Shield and the multipliers after loading ([UR-005](#ur-005), [UR-006](#ur-006)), evening hours ([UR-014](#ur-014)), drowning ([UR-008](#ur-008)), the second Invulnerability potion ([UR-012](#ur-012)).
3. **Decide about balance on purpose.** Shields that do not block, the ice hound and drowning are part of how hard the game feels. A port should keep the original behaviour as an option.
4. **Repair by cause**, with the list of [section 6](#6-systematic-causes): one helper for "angle plus random turn", one for "timer has ended", one for "damage from a property", and a debug check when the object of a deleted reference is used.
5. **Test in the game** what is only *likely* or *possible* here. The quickest tests: save under serpent venom; load with a locked target, twice; put on the Mage Shield and compare fire damage; drink two Invulnerability potions; stand in the second half of a double door; try to put something into a chest.
6. **Before any modern build**: work through [8.4](#84-what-a-port-or-a-modern-compiler-must-watch), unite the copied types, then remove padding and false `volatile`.
