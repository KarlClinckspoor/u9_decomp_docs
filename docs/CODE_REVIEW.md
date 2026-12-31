# Code review of the original program (u9.exe)

Reviewed on 2026-12-23. The findings from [UR-157](#ur-157) on were added later, up to 2026-12-30 ([section 5.5](#55-added-after-the-review)). The matched source keeps every fault; our clang build (`u9_clang.exe`) can correct 34 of them with 33 switches ([section 9](#corrected-by-switches)). **Most findings were not tried in the running game**. Tried were UR-001 to 009, 012, 015 and 017, and all from UR-157 on except UR-158. For the others, what the player sees is worked out from the code and the game data.

Contents: [1 What was reviewed](#1-what-was-reviewed) · [2 How](#2-how) · [3 Limits](#3-limits) · [4 Summary](#4-summary) · [5 Findings](#5-findings) · [6 Systematic causes](#6-systematic-causes) · [7 Checked and dropped](#7-checked-and-dropped) · [8 Fragile spots of the reconstruction](#8-fragile-spots-of-the-reconstruction) · [9 Recommendations](#9-recommendations)

## 1. What was reviewed

The C++ source of Ultima IX's `u9.exe` (version 1.19f), recovered by decompilation. Compiled with Visual C++ 5, all 10,147 functions and data tables match the original. **A fault described in sections 4 to 7 is therefore a fault of the original program**, not of the reconstruction. Faults that belong only to the reconstruction are in section 8.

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

**Clang build** = the program with its functions compiled anew from this source; see the [Linux port](LINUX_PORT.md).

## 3. Limits

* No run of the game, except for [UR-001](#ur-001), [UR-002](#ur-002), [UR-003](#ur-003), [UR-004](#ur-004), [UR-005](#ur-005), [UR-006](#ur-006), [UR-007](#ur-007), [UR-008](#ur-008), [UR-009](#ur-009), [UR-012](#ur-012), [UR-015](#ur-015), [UR-017](#ur-017), [UR-157](#ur-157) and [UR-159](#ur-159) to [UR-181](#ur-181). Effects such as "crash" mean: the program reads or writes at an address that is not valid.
* **Frame rate.** The main loop, `GameTick::Run` (49CEF0), waits until `GetTickCount` has changed. On Windows NT and its successors that clock normally moves in steps of 10 to 16 ms, so the game runs at no more than about 64 to 100 frames per second there. Faults that need more than 100 or 200 frames per second appear only where the clock is finer (another system, a compatibility layer, a port). Numbers "per frame" below name the frame rate they are meant for.
* Which objects, links and scripts the maps contain was not searched. Where this decides whether a fault appears, the entry says so.

## 4. Summary

The review of 2026-12-23 gave 2 critical, 15 high, 59 medium and 78 low findings. The 25 added since ([section 5.5](#55-added-after-the-review)) are 10 critical, 12 high, 1 medium and 2 low. Eleven claims did not hold as written ([section 7](#7-checked-and-dropped)). The numbers UR-060 and UR-072 are no longer used.

| Id | Severity | Where | What | Confidence |
|---|---|---|---|---|
| [UR-001](#ur-001) | critical | `SerpVenomEffect::SerpVenomEffect` (638540) | A game saved while silver serpent venom works crashes at every load | confirmed |
| [UR-002](#ur-002) | critical | `NpcManager::Shutdown` (4F5D60) | Loading with a locked target uses a deleted model | confirmed |
| [UR-003](#ur-003) | high | `PoisonCamCon::Load` (507DA0) | A game saved while poisoned loads wrongly | confirmed |
| [UR-004](#ur-004) | high | `NpcManager::GetSideOfNpc` (4F8D10) | Shields and parries almost never stop a blow | confirmed |
| [UR-005](#ur-005) | high | `NpcRecord::ApplyEquipEffect` (4F42F0) | The Mage Shield does not protect against fire, cold and lightning when it is put on | confirmed |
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
| [UR-016](#ur-016) | high | `AutomaticDoorTimer::Run` (63CC30) | Automatic double doors do not notice anyone standing in the second half | likely |
| [UR-017](#ur-017) | high | `ObjectStore::SaveGame` (4D0DF0) | A save can miss all changes of the world without a message | likely |
| [UR-160](#ur-160) | critical | `RigidBody::MoveTo` (4ECCC0) | At a high frame rate things hang in the sky, among them the relics of the shrines, so the story cannot be finished | confirmed |
| [UR-162](#ur-162) | critical | `Spell_OnCastAnimEnd` (5EC650) | The end of a casting animation can crash the game, also in the duel in the Abyss that the story needs | confirmed |
| [UR-163](#ur-163) | critical | `CameraMove::Save` (546940) | A game saved during a camera flight can crash after loading | confirmed |
| [UR-168](#ur-168) | critical | `FadeArmorProcess::PostLoad` (641AE0) | A game saved within 2 seconds of drinking a white potion crashes at every load | confirmed |
| [UR-169](#ur-169) | critical | `SpellArmageddon::Save` (645FB0) | A game saved while Armageddon is being cast crashes at every load | confirmed |
| [UR-170](#ur-170) | critical | `NpcManager::WeaponHit` (4F9BE0) | A game saved in the last frame before a blow lands crashes at every load | confirmed |
| [UR-171](#ur-171) | critical | `AnimateWardrobeProcess::Load` (5E60B0) | A game saved while the doors of a wardrobe move crashes at every load | confirmed |
| [UR-172](#ur-172) | critical | `AvatarView_EndTargeting` (436A40) | A game can be saved during Time Stop, and loading it damages the scheduler | confirmed |
| [UR-173](#ur-173) | critical | `PlayerControl::WalkToSeat` (523EE0) | A game saved while sitting or lying damages the movement of the Avatar for good | confirmed |
| [UR-181](#ur-181) | critical | `SaveGame::SaveToSlot` (51D250) | If the temporary file cannot be written, saving deletes the older save | confirmed |
| [UR-157](#ur-157) | high | `Game_RecenterView` (49C990) | Closing the program during a conversation crashes | confirmed |
| [UR-161](#ur-161) | high | `Trigger_ConcealObject` (54F350) | Leaving the map while a thing with a sound vanishes crashes | confirmed |
| [UR-165](#ur-165) | high | `SaveGame::LoadFromSlot` (51DD50) | "New Game" does not begin anew | confirmed |
| [UR-166](#ur-166) | high | `TurnToAngleProcess::Run` (4B5290) | Somebody who leaves the loaded area while turning can crash the game | confirmed |
| [UR-167](#ur-167) | high | `NpcManager::HitsWall` (4FA670) | Somebody who strikes while the map changes crashes the game | confirmed |
| [UR-174](#ur-174) | high | `InvulnerabilityProcess::InvulnerabilityProcess` (63AD90) | A game saved within 5 seconds of a purple potion leaves the Avatar invulnerable | confirmed |
| [UR-175](#ur-175) | high | `SpellInvis::SpellInvis` (63E850) | Invisibility can stay for good after a map change or a load | confirmed |
| [UR-176](#ur-176) | high | `NpcManager::RemoveAI` (4F7010) | Changing the map with a locked target can crash | confirmed |
| [UR-177](#ur-177) | high | `SpellLight::SaveForMapChange` (651D10) | Two Light spells and a map change crash | confirmed |
| [UR-178](#ur-178) | high | `SpellInfernalArmor::Terminate` (6423E0) | Infernal Armor cast while a white potion works can crash when it ends | confirmed |
| [UR-179](#ur-179) | high | `Avatar_EquipArmor` (413A50) | Loading after the Chest of the Troll was worn, then changing armor or map, crashes | confirmed |
| [UR-180](#ur-180) | high | `PlayerControl::LieDown` (524D80) | Loading while lying in bed leaves the game 200 times too fast | confirmed |

The medium findings are in [5.3](#53-medium), the low ones in [5.4](#54-low); [5.5](#55-added-after-the-review) holds those added later.

## 5. Findings

### 5.1 Critical

<a id="ur-001"></a>
**UR-001: A game saved while silver serpent venom works crashes at every load**

* **What happens:** Every attempt to load that saved game crashes. The save is lost unless an older one exists.
* **When:** Any save made while the venom is active: for 30 seconds after drinking, or up to 60 after several doses. **Also:** loading any other game while the venom works crashes at once.
* **Why:** The venom is a process that is saved (`SaveGame::SaveWorld` (51EC10), type 0xD2). When it is built again (`SaveGame::LoadWorld` (51EFA0)), its loading constructor runs the normal start code, `SerpVenomEffect::Init` (638840), although the drinker is not known yet. The start code asks the empty reference for its creature record (`GameObject::GetNpcRecord` (4BF6A0)) and reads near address 0. The second case: a load deletes the health panel first (`WorldGump::ClearPanels` (498170)); then the destructor of the venom, `SerpVenomEffect::~SerpVenomEffect` (6386F0), flashes that panel.
* **Where:** `SerpVenomEffect::SerpVenomEffect` (638540), `SerpVenomEffect::Init` (638840); started by `DrinkPotionProcess::StartSerpentVenom` (62D0B0).
* **How sure:** Confirmed in the machine code; both crashes seen in the clang build on 2026-12-24.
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
**UR-003: A game saved while poisoned loads wrongly**

* **What happens:** The green edge of the screen jumps or is missing. In rare cases the game reports an error and the save can never be loaded.
* **When:** Saved while the Avatar is poisoned. The rare case needs the end of a 4096-byte file buffer to fall inside a certain 14 bytes: about 1 in 300 of these saves.
* **Why:** For the present file version the last five fields are **written** instead of read. The old C library does not refuse this: it puts the 14 bytes into the read buffer and moves on, so the place in the file stays right. Only at the end of the buffer does the write fail; then the rest of the load is skipped.
* **Where:** `PoisonCamCon::Load` (507DA0), counterpart `PoisonCamCon::Save` (507CD0); process started by `NpcManager::ApplyPoison` (4F9850).
* **How sure:** Confirmed in the machine code, with the library functions. The rate is calculated; among 480 saves made for a test one was of this kind, and the original set its error mark while loading it. Tried in the clang build: with the repair the green edge goes on where it was; without it, it does not.
* **Repair:** Call the read function (`SaveGame::Read` (5221B0)) five times instead of the write function (`SaveGame::Write` (522160)).

<a id="ur-004"></a>
**UR-004: Shields and parries almost never stop a blow**

* **What happens:** A raised shield does nothing against an attacker who looks at his victim, from whichever side he strikes. This holds for the Avatar and for creatures. The flinch animation is always the one for a blow from behind.
* **When:** Every hit in close combat. For arrows the side is wrong too; that changes only the flinch and where the arrow sticks.
* **Why:** A block needs the answer "front". The side is worked out from the direction attacker to victim and the stored rotation of the **attacker**; it should be that of the victim. A stored rotation is the heading plus 180 degrees (`UAMovementCon::UpdateRotation` (5829D0)), so an attacker who looks at his victim always gives "behind". "Front" comes out only if he looks away from the victim.
* **Where:** `NpcManager::GetSideOfNpc` (4F8D10); used by `NpcManager::ApplyMeleeDamage` (4F79D0) and `NpcManager::ApplyNaturalDamage` (4F82F0), and then by `AI_Humanoid::BlocksWeaponAttack` (4B8CF0); for arrows by `NpcManager::ApplyBowDamage` (4F86B0).
* **How sure:** Confirmed in the machine code. Tried in the clang build on 2026-12-25, with the Mage Shield (40 %) and a creature that looks at the Avatar: 0 of 30 blows from the front blocked; repaired 10 of 30 from the front and 0 of 30 from behind. An earlier version of this page said that blocks also work from behind; that was wrong, because it left out the 180 degrees.
* **Repair:** Use the direction of the victim, as `NpcManager::GetSideOfPoint` (4F8E70) does.

<a id="ur-005"></a>
**UR-005: The Mage Shield does not protect against fire, cold and lightning when it is put on**

* **What happens:** The shield should lower damage from fire, cold, lightning and two more kinds by 10 percentage points. Putting it on changes nothing; it only blocks.
* **When:** Always, unless intelligence happens to rise while it is worn.
* **Why:** Effect 9 should work out the damage values again. The code compares the **address of a function** with 0 instead of calling the function, so this branch never runs. The Mage Shield (type 0x1348) is the only item with effect 9.
* **Where:** `NpcRecord::ApplyEquipEffect` (4F42F0) (test at 4F4764) and `NpcRecord::RemoveEquipEffect` (4F4910); the function that never runs from here is `AI_Avatar::UpdateDamageMultipliers` (418060).
* **How sure:** Confirmed in the machine code and in the item table. Tried in the clang build on 2026-12-24: the factor for these kinds of damage stays 1.0 with the shield on; repaired it is 0.9, and 1.0 again without the shield.
* **Repair:** Call the function that the comparison names, or remove the test. Tested.

<a id="ur-006"></a>
**UR-006: Protection by intelligence is lost at every load**

* **What happens:** Intelligence lowers damage from fire, cold, lightning and two more kinds to 95, 90 and 80 per cent (not damage of the pure magic type 0x100). After loading a game the Avatar takes full damage again.
* **When:** Every load, until intelligence is raised the next time.
* **Why:** The values are worked out only when intelligence rises (`NpcRecord::IncreaseIntelligence` (4F4120)). They are not saved (`AI_Avatar::Save` (416490), `AI_Avatar::Load` (416660), `AI_Base::Load` (43C760)), and a new AI object starts with 1.0 (`AI_Base::AI_Base` (43BFF0)). Nothing works them out after loading.
* **Where:** `AI_Avatar::UpdateDamageMultipliers` (418060)
* **How sure:** Confirmed in the machine code; all callers were searched. Tried in the clang build on 2026-12-24: with intelligence 3 the factor is 0.8 before and 1.0 after a load; repaired it stays 0.8.
* **Repair:** Work the values out once at the end of loading. Tested.

<a id="ur-007"></a>
**UR-007: "Next target" often switches the lock off**

* **What happens:** Instead of going on to another enemy, the target lock ends.
* **When:** When the next enemy in the list is hidden or too far away, or when the present one is the last.
* **Why:** Only the one enemy after the present target is tested. If it does not fit, the loop runs to the end of the list. The line that should start again with the first enemy can then never be reached.
* **Where:** `NpcManager::LockNextTarget` (4F9340); called by `KeyCommand_ToggleTargetLock` (4F5830), `KeyCommand_NextTarget` (4F58D0) and `NpcManager::RemoveAI` (4F7010).
* **How sure:** Confirmed in the machine code. Tried in the clang build on 2026-12-24: with two enemies the lock goes first, second, none; repaired it goes round. The test for sight was switched off for this.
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
**UR-009: The ice hound's pause of 200 seconds between two Freeze spells is lost**

* **What happens:** The ice hound freezes far more often than its data says.
* **When:** Every fight with an ice hound. The pause of 200 s is over after about 2.6 s at 60 frames per second (4.5 s at 20). What still holds it back is a general pause of 5 s after a cast, and that it must bite once before it can cast again.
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
* **Why:** A long calculation from mana, damage and cost chooses a spell and stores it, but the call always casts spell 10.
* **Where:** `AI_SlasherDemon::OnAnimEvent` (5299F0) (constant at 529BB2)
* **How sure:** Confirmed in the machine code.
* **Repair:** Pass the chosen spell to the call.

<a id="ur-012"></a>
**UR-012: A second Invulnerability potion takes the protection away**

* **What happens:** Drinking a second purple potion while the first works ends the protection instead of extending it.
* **When:** Whenever two are drunk within the time of the first.
* **Why:** The second potion adds 5 s to the process that is already running and ends its own process, but the destructor of that one clears the mark "invulnerable". The running process sets the mark again only if **all** marks of the creature are 0, which is seldom so: a negation is in the wrong place.
* **Where:** `InvulnerabilityProcess::InvulnerabilityProcess` (63AD90), `InvulnerabilityProcess::~InvulnerabilityProcess` (63AFE0), `InvulnerabilityProcess::Run` (63AF60)
* **How sure:** Confirmed in the machine code. Tried in the clang build on 2026-12-24: with the second potion two seconds after the first the mark is gone at once; repaired it lasts ten seconds.
* **Repair:** Test only the one mark in Run. Better: clear it in the destructor only if this process set it. Testing the one mark in Run is enough. Tested.

<a id="ur-013"></a>
**UR-013: The Death spell decides by what was in memory before**

* **What happens:** The same cast on the same creature does 100 damage or its full health.
* **When:** Every cast of Death. If the memory held a number above 100, the damage is 100, whatever the health of the target; else it is the health. (Targets with a base health of 100 or more are refused before.)
* **Why:** The limit of 100 is tested on the damage field **before** it has a value. The health of the target was meant.
* **Where:** `SpellDeath::SpellDeath` (63DA70) (test at 63DB8C)
* **How sure:** Confirmed in the machine code. How often each case occurs is unknown.
* **Repair:** Set the field from the health of the target, then test it.

<a id="ur-014"></a>
**UR-014: Evening lines in conversations are never spoken**

* **What happens:** Peasants, guards, townswomen and James never speak their evening lines, and travellers never speak their lines for the night.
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
* **How sure:** Confirmed in the machine code: no other conversation touches the flag. That no trigger script sets it is taken from the notes. Tried in the clang build on 2026-12-24: in state 25 neither the flag nor an item arrives; repaired, both do.
* **Repair:** Invert the test ("not yet given") and correct the item number. The number alone is not enough: `ConversationProcess::GiveItemQuantity` (61A920) only adds to an item that is already carried ([UR-159](#ur-159)); `GiveItemToNpc` (61A5A0), called twice, works. Tested.

<a id="ur-016"></a>
**UR-016: Automatic double doors do not notice anyone standing in the second half**

* **What happens:** The door closes on the Avatar, or stays open for no reason.
* **When:** At the second half of an automatic double door.
* **Why:** The distance to the second half is measured to a position that was never read. The first half does it right.
* **Where:** `AutomaticDoorTimer::Run` (63CC30)
* **How sure:** Confirmed in the code. How visible it is depends on the leftover value.
* **Repair:** Read the position of the second half before measuring.

<a id="ur-017"></a>
**UR-017: A save can miss all changes of the world without a message**

* **What happens:** The saved game looks fine, but taken, moved and dropped things are back in their old places after loading.
* **When:** When the files of the fixed objects in the game folder cannot be opened **for writing**: a protected folder, files copied from a CD and still marked read-only.
* **Why:** Before the changed objects are written, the file of the fixed ones is opened with write access too, although it is not changed. If this fails, nothing of the map is written. `SaveGame::SaveWorld` (51EC10) does not look at the result.
* **Where:** `ObjectStore::SaveGame` (4D0DF0)
* **How sure:** The code is confirmed in the machine code. Whether it happens depends on the installation, so it is not rated critical. Tried in the clang build with write-protected files: the world was not written; repaired it was.
* **Repair:** Do not open the fixed file for writing, and pass the error on to the player.

### 5.3 Medium

Fixes are given in a few words. C = confidence: c confirmed, l likely, p possible.

**Combat, creatures and damage**

| Id | Where | What | Repair | C |
|---|---|---|---|---|
| UR-018 | `AI_VampireBat::OnHit` (5B2D50) | The health of the vampire bat (a ratio, at most 1) is compared with 25.0. The test is always true: at the first hit every bat attacks and no longer avoids light. | compare with 0.25 | c |
| UR-019 | `Usecode_TouchFireball` (659A30), `Usecode_TouchFireTrap` (659AF0), `Usecode_TouchSpike` (5EB470), `Usecode_TouchFireMissile` (633200) | Trap damage from property 0x10 is cut to a signed byte before the limit. From 128 (fire traps from 43, as it is tripled) the damage is negative. Needs such a value on the map. | limit first | l |
| UR-020 | `Arrow_ExplodeFire` (517040), `Arrow_ExplodeMana` (517160) | The explosion of fire and mana arrows names the arrow as attacker, not the shooter. A shooter within 64 units (fire) or 128 units (mana) of the target is hurt too, and the victims do not know who attacked them. | pass the shooter | c |
| UR-021 | `Usecode_DefaultDamage` (623B60) | A thing loses durability only if the damage is **smaller** than what is left. A strong blow never breaks a normal item. | treat larger damage as "destroyed" | c |
| UR-022 | `CombatMult::ApplyMultiplier` (449F10) | Factors of 0 are left out of the product. A creature immune to one of two damage kinds takes the full other one. | decide by kind | p |
| UR-023 | `SpellDeath::Run` (63E130) | Death: damage per frame is cut to a whole number, so part of it is lost at high frame rates. | keep the rest | c |
| UR-024 | `NpcObjectTable::InitNpc` (4F29D0) | The last free creature record counts as "none": 159 spawned creatures at most, not 160. The next one stands still without AI. | compare with "less than" | c |
| UR-025 | `AI_Liche::Save` (4D47A0), `AI_Liche::Load` (4D47B0) | The Liche saves only its base part. After loading it has forgotten its form, timers and helpers, and can call three more. | save the fields | l |
| UR-026 | `AI_GiantRat::Save` (4A7FE0), `AI_GiantRat::Load` (4A8140) | The giant rat saves constants instead of its state. | save the fields | c |
| UR-027 | `SkeletonReform::CollectBones` (527500) | Skeletons: for each bone only the first one near is looked at. Two skeletons that died side by side can stop each other from rising. | go on to the next bone | c |
| UR-028 | `AI_SlasherDemon::Update` (528FE0) | The Slasher's ether cloud returns only on one exact day. If the demon is not updated then, it never returns. | "day or later" | l |
| UR-029 | `AI_Wolf::Update` (5BEEF0), `AI_Wolf::UpdateBlockedTimer` (5C0380) | Wolves and dogs: the 5 s wait at a blocked way ends after about two frames, because the whole clock value is subtracted, not the time that has passed. | compare with the clock | c |
| UR-030 | `AI_Chicken::UpdateIdleAction` (437A00), `AI_Dragonfly::FlyToRandomPoint` (451E90), `AI_Swan::OnMoveEnded` (53FB30) | Chicken, dragonfly and swan: degrees added to radians. The present heading is almost lost. So they do not turn a little from where they look, but to a random direction around one fixed direction of the world: within 90 degrees (chicken) or 45 degrees (dragonfly, swan; 30 for a blocked swan). | convert the turn alone | c |
| UR-031 | `AI_Avatar::GetAimPitch` (4181D0) | Aiming: "within 45 degrees" is asked with 45, but `AI_Base::IsFacingNpc` (43DDB0) expects radians. The test always passes. | 0.785 instead of 45 | c |
| UR-032 | `AI_SeaMonster::Update` (5226E0) | Sea monster: the second of two tests for "near" compares the **squared** distance with the plain radius R (normally 1200). It is true only within about 35 units instead of 1200. The first test, squared distance against 0.8 x R x R, is right. | square the radius | c |
| UR-033 | `HighwayManager::MoveAlongHighway` (4B5E50) | Travellers on roads outside the loaded area: the shorter axis is scaled by the longer one after that has already been cut. They leave the road for a while. | keep the uncut value | c |
| UR-034 | `BruteMoveCon::OnFootstep` (4300A0) | The shaking caused by a brute's steps grows again beyond 3000 units, since the strength becomes negative. | stop at 0 | c |

**Spells and potions**

| Id | Where | What | Repair | C |
|---|---|---|---|---|
| UR-035 | `SpellInvis::Run` (63EB10), `SpellInvis::RestoreAfterMapChange` (63ECB0) | Invisibility **replaces** all marks of the caster by one, instead of adding it. "Invulnerable" and others are lost. | add the bit | c |
| UR-036 | `FireRingWatcher::Run` (63F320) | Ring of Fire: the loop over the lights lowers the number of creatures. Some in the ring are not burned. | lower the right counter | c |
| UR-037 | `SpellInferno::Run` (6476B0), `SpellInferno::SpellInferno` (647350) | Inferno: with nobody near, all four waves pass within a few frames and the mana is lost. The time to the first wave is never set. | wait in this case too; set the timer | c |
| UR-038 | `StaticFlameThrower::Run` (64BA30) | Static flame thrower: a flame with a new damage roll in every frame. | add a timer | l |
| UR-039 | `SpellFog::Save` (64FDC0), `SpellFog::Load` (64FDE0) | Fog does not save the old storm. After loading, the end of the spell moves the storm to a random place. | save the fields | c |
| UR-040 | `SpellFog::Run` (64FE90) | Fog cast from an item has no time limit; all other lasting spells have one. | add one | p |
| UR-041 | `SpellCrystalBarrier::CanCastAt` (640690) | Crystal Barrier: the first barrier or creature found decides if the place is free; others are not looked at. | test all | c |
| UR-042 | `SpellManager::FindSpellNode` (5F0060) | The marks "caster fits" and "target fits" stay set from one spell to the next in the list. Spells of two creatures can be mixed up. | clear them for each entry | c |
| UR-043 | `SpellCharm::~SpellCharm` (64C720) | A second Charm on the same creature: the end of the first frees it although the second still works. | test who charms | l |
| UR-044 | `SpellLightningStorm::Run` (646E60), `SpellAcidRain::Run` (648070), `SpellFlameThrower::~SpellFlameThrower` (64B590) | Lightning Storm, Searing Rain and Bolt of Flame use a target or process without testing if it still exists. A crash is possible if it vanishes at that moment. | test first | l |
| UR-045 | `SpellCreateReagents::ChooseReagent` (6508D0) | Create Reagents: the ground texture is an index into 58 entries without a limit. Other textures read what follows. | test the limit | c |
| UR-046 | `CreeperGrowProcess::Run` (4421F0) | The creeper plant grows in about 1 s instead of 24 s. | set the start time to now in each frame | c |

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
| UR-061 | `OrsonConversationProcess::Run` (6EC4E0), `TysonConversationProcess::Run` (6E5000) | Orson's warning (flag 52) and the first meeting with Tyson (flag 756) are locked behind their own flag. | turn the test round | c |
| UR-062 | `PegLegJoeConversationProcess::Run` (6B8620) | Peg Leg Joe takes no gold for a donation but gives the mana. The penalty for a lie counts item type 1 instead of gold. | take the gold; type 0x38C | c |
| UR-063 | `LorenceConversationProcess::Run` (6B4410), `JamesConversationProcess::Run` (69E420) | Shop data: the Sextant line has a quote mark instead of `$`. The reader (`BookGump::BuildSellPage` (42D2A0)) runs into the next line: 30 instead of 49 gold, and no cannonballs can be sold. | correct the text | c |
| UR-064 | `PhillipaConversationProcess::Run` (6BFB10) | Shop data: Phillipa's "Cure Potion" is type 833, the black potion. Anyone who buys it gets no cure. | correct the number | c |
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
| UR-083 | `CreeperGrowProcess::Load` (442150) | ✓ | loading writes the elapsed time instead of reading it, see [UR-003](#ur-003). The field was never set, so the plant can jump to a huge size in the first frame after loading and keep it (by reading, not tried). The window is about one second |
| UR-084 | `AI_Demon::UpdateFadeIn` (448BF0) | ✓ | a demon fades in too fast above 250 frames per second |
| UR-085 | `AI_Base::NoticeEnemies` (43EAB0) | ✓ | if the best enemy is not visible, no other is tried in that frame |
| UR-086 | `Area::SpawnRandomObject` (413660) | ✓ | spawn chance is one per cent higher than written; 0 still spawns |
| UR-087 | `ActivityGesture::Terminate` (4093D0) | ✓ | a tool can stay in the hand after a gesture; the call to remove it is missing |
| UR-088 | `NpcManager::IsStandingOnNpc` (4F7610) | ✓ | "stands on another creature" measures its own body each time |
| UR-089 | `UAAnimCon::StopAnimation` (559260) | ✓ | blending over to another animation always takes the time of one fixed slot |
| UR-090 | `UAMovementCon::ExecuteJump` (57F310) | ✓ | a jump blocked at the very start does not call the "done" function |
| UR-091 | `Weather::UpdateSunlight` (5B9F90) | ✓ | one value of the sun light is mixed wrongly between fair weather and storm |
| UR-092 | `ItemGump::MoveToGumpUnderMouse` (5CD750) | ✓ | a dragged item jumps for a moment over another window (y taken off x) |
| UR-093 | `ContainerGump::Open` (5C95A0) | ✓ | a window left partly beyond the left edge of the screen opens at the mirrored place |
| UR-094 | `FloatingItem::FloatingItem` (54C440) | ✓ | all floating things bob in step: the random start is 0 to 1 instead of 0 to 3000 ms |
| UR-095 | `LightManager::SortLights` (4DBAD0) | ✓ | lights are sorted by one step per frame |
| UR-096 | `UAMovementCon::SetStrideForAnimation` (582CA0) | ✓ | one animation has a stride of 2507 units, others 25 to 201; probably a typo |
| UR-097 | `Usecode_TouchForceField` (6354A0) |  | linked force fields run the script for entering when the contact ends |
| UR-098 | `AnimateWindmill::Run` (63A830) |  | the windmill head turns by a fixed angle per frame, so faster at a high frame rate |
| UR-099 | `Light::UpdateFlicker` (4D61C0) |  | flickering lights light all models near them again in every frame |
| UR-100 | `AvatarMovementCon::StopMoving` (4196B0) |  | "not the same gesture twice" compares with a value that was never set |
| UR-101 | `SpellTeleport::Run` (649350) |  | a refused Teleport probably costs mana |
| UR-102 | `SpellFreeze::Run` (64DD60) |  | a creature stays frozen if Freeze is ended from outside |
| UR-103 | `SpellFullHeal::SpellFullHeal` (64BCF0) |  | the timer of Full Heal is not saved |
| UR-104 | `SoundTemplate::PickRandomSound` (531D60) |  | if all sounds of a group have weight 0, the sound number returned is garbage; the data was not checked |
| UR-105 | `RupertConversationProcess::Run` (6AFDE0) |  | the Blackrock Sword that needs a night is ready at once: the test asks "hour not 0" |
| UR-106 | `MathisConversationProcess::Run` (67E150), `SionaConversationProcess::Run` (6E65A0) |  | the question for the name is offered only when the name is known |
| UR-107 | `AlgarConversationProcess::Run` (6D4CF0), `KilliganConversationProcess::Run` (6F94C0), `CiaraConversationProcess::Run` (6902E0), `SgtLambertConversationProcess::Run` (6A7660), `GenericWrongGuardConversationProcess::Run` (68A7F0), `BjornConversationProcess::Run` (6E21B0) |  | lines behind flags that nothing sets |
| UR-108 | `BaneConversationProcess::Run` (66C170), and those of Gwenno, Lindonia and Montego |  | a loss of mana without "only once" |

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
| UR-125 | `HandleTable_AddReference` (4C39B0) |  | the table of object references grows by 256 entries when it is full; only when no memory is left does the game end with the message "Too many nearby items". (In 1.18 the table had a fixed size of 2,048.) |
| UR-126 | `ActiveChunk::SetDetailLevel` (52B770) |  | the replacement for a mesh that cannot be built can itself be missing when memory is full |
| UR-127 | `AI_MagicDart::CanCharge` (4DEB00) |  | the magic dart keeps clock times in `float`; they lose precision after about 4.7 hours of Windows running |
| UR-128 | `SoundManager::UpdateMusic` (536970) |  | a message box in each frame after 49.7 days of Windows running |
| UR-129 | `BitmapFlx::AllocateMemoryBitmap` (41DE40) |  | the search for a free picture number does not see the end of its table |
| UR-130 | `GlideRasterizer::Initialize` (59F4D0) | ✓ | Glide without its DLL crashes; it is the built-in default, but not the shipped one |
| UR-131 | `PathGrid::PathGrid` (503F70) |  | a walk to the place where the creature already stands divides by zero |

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
| UR-139 | `InitGlobal_VectorSmallestPositive` (5B34C0) |  | a vector meant to hold the most negative numbers holds the smallest **positive** ones |
| UR-140 | `TextPaginator::LayoutLine` (5C6B10) | ✓ | a page with several columns would skip every second one |
| UR-141 | `TextPaginator::AddStep` (5C6520) |  | undo sizes are added twice and taken off once |
| UR-142 | `ListBox::SetSelection` (5D32C0) | ✓ | a wrong line number is set to -1 and then stored all the same |
| UR-143 | `BindRitual::CheckIngredients` (65DFC0) | ✓ | without a scroll the spell number of a binding was never set (reached only with 5 lit candles) |
| UR-144 | `Spit_StartTurning` (6553D0) | ✓ | the object is not set when several spit parts are found |
| UR-145 | `GumpDispatcher::PushEvent` (5C3680) |  | with 32 waiting events the ring counts as empty |
| UR-146 | `Matrix34::Invert` (4E2F40) |  | a matrix without inverse is not noticed |
| UR-147 | `LightManager::Save` (4DC570) |  | one light setting is saved twice |
| UR-148 | `InvulnerabilityProcess::InvulnerabilityProcess` (63AD90) |  | processes that are not saved share type 0, so the search for the running potion can find another |

**Unused code**

| Id | Where | ✓ | What |
|---|---|---|---|
| UR-149 | `Random_FloatRange` (4E1B80), `Physics_PushArea` (6232B0) |  | the random number between two limits subtracts the lower limit instead of adding it |
| UR-150 | `D3DMath_QuaternionSlerp` (445600), `D3DMath_QuaternionMultiply` (445520) |  | two quaternion functions with wrong signs |
| UR-151 | `CharacterFile_SaveGoldAndArrows` (555760) |  | the export writes the gold as the number of arrows |
| UR-152 | `SystemPalette::SystemPalette` (5E3CD0), `ShapeAnimation::NextFrame` (5E5890) |  | twice as many palette entries are read as intended; an animation mode that stops at picture 0 or 2 |
| UR-153 | `ElementInstance::GetReach` (5A6E00) |  | the first mesh reference is overwritten |
| UR-154 | `BeeLinePathFind::Save` (4B4220), `BeeLinePathFind::Load` (4B4400), `WaitToHurl::Save` (4B37D0) | ✓ | save and load do not fit together; no shipped way creates these processes |
| UR-155 | `UseKeyProcess::Run` (63D2E0) |  | locking one half of a double door unlocks the other |
| UR-156 | `UAAnimCon::Attach` (558020) |  | a test with its two limits swapped can never be true |

### 5.5 Added after the review

Found later, mostly in the running game, from 2026-12-24 to 2026-12-30. All were checked in the source and the callers. UR-171 to UR-181 come from a second review by reading, made outside, and were then tried in the running original: a test program called the functions, nobody played there. A crash is rated below critical where nothing is lost and the conditions are narrow.

<a id="ur-157"></a>
**UR-157: Closing the program during a conversation crashes** (high)

* **What happens:** Closing the program during a conversation crashes: the interface is deleted before the conversation, which then still uses it.
* **Where:** `Game_RecenterView` (49C990), `ConversationProcess::LeaveConversationMode` (61DBE0)
* **How sure:** Seen in the running original.

<a id="ur-158"></a>
**UR-158: Four rows of two animation tables are never found** (low)

* **What happens:** Only 28 of the 32 rows of each table are searched; the four for a light in the hand are never found.
* **Where:** `Combat_GetHitReactionAnim` (414360), `Combat_GetKnockbackAnim` (414390)

<a id="ur-159"></a>
**UR-159: Gifts reach only somebody who has such a thing already** (medium)

* **What happens:** For everything but gold it only adds to an item that the person already carries, else it does nothing and says nothing. Lydia's three apples ("take some food before you go", state 6) reach only an Avatar who has an apple already. The same call hands potions and Serpentwyne to Alara, Flann and Hayley.
* **Where:** `ConversationProcess::GiveItemQuantity` (61A920)
* **How sure:** Seen in the clang build for the Avatar.

<a id="ur-160"></a>
**UR-160: At a high frame rate things hang in the sky, among them the relics of the shrines, so the story cannot be finished** (critical)

* **What happens:** A step shorter than 1.41 units counts as rest: the speed is halved, and after 2 s the body is given up. So at a high frame rate nothing starts to fall: from about 40 frames per second in 1.19f, from about 330 in the GOG version, whose physics clock runs ten times as fast. The rune and the relic of a cleansed shrine then hang in the sky (all eight shrines), and without these relics the barrier before Terfin stays.
* **Where:** `RigidBody::MoveTo` (4ECCC0), `RigidBody::Update` (4ED440)
* **How sure:** Seen in the running original, 2026-12-26.
* **Repair:** Add up the time until 33 ms have passed, then take one step.

<a id="ur-161"></a>
**UR-161: Leaving the map while a thing with a sound vanishes crashes** (high)

* **What happens:** Leaving the map while an object fades out (2 to 4 s) crashes if it has a sound that lasts longer than the fade: the map change ends the fading, and this starts a `DelayConcealDestroy` to wait for the sound; its `Process::AddObject` needs the current object store (8515E8), which is 0 by then (signal at 4C924C). Without a sound the thing is hidden at once and nothing happens.
* **Where:** `Trigger_ConcealObject` (54F350), called by `FadeItem::Terminate` (54D210) and `ScaleItem::Terminate` (54DA50)
* **How sure:** Seen in the running original, 2026-12-26.
* **Repair:** **Corrected** by the switch `fade-on-leaving` (protect): do not wait for the sound when the map is being left; the thing is hidden or deleted as meant.

<a id="ur-162"></a>
**UR-162: The end of a casting animation can crash the game, also in the duel in the Abyss that the story needs** (critical)

* **What happens:** The test takes the types 0x6A to 0x9A for spells, but the last three are helpers of spells: 0x98 `BlowItems` (Gust), 0x99 `FadeArmorProcess` (Infernal Armor), 0x9A `FireRingWatcher` (Ring of Fire). Their tables have 21 functions, those of spells 25. If a helper gets the process number of a spell that has just ended, the end of the casting animation calls slot 058, behind the end of the table: with Gust a jump to a number that is no code, with the other two a destructor of another class (4C3BA6).
* **Where:** `Spell_OnCastAnimEnd` (5EC650) and nine more functions with a copy of the test "is this process a spell"
* **How sure:** Seen in the duel of Lord British and Blackthorn in the Abyss, which the story needs: one run of the original, the same in three exact repeats, and once in our build; two runs with other timing went well. Gust and Infernal Armor: shown by a call only. Inferno cast 12 times in a row by calls, 0.6 s apart, also ends the original (4C3BA6), and our build only with this switch off (2026-12-30).
* **Repair:** **Corrected** by the switch `spell-watcher` (protect): the range ends at 0x97.

<a id="ur-163"></a>
**UR-163: A game saved during a camera flight can crash after loading** (critical)

* **What happens:** The last fields of a camera flight, among them the state of the interface to go back to (B0, B4, B8), are saved as zeros and thrown away when loading; the constructor for loading does not set them either. After loading a save made during a flight they hold what was in the memory. If B0 is not 0, the end of the flight sets the interface to a state that does not exist: crash at 5AE756. If it is 0, the interface stays hidden, because its own save says "hidden".
* **Where:** `CameraMove::Save` (546940), `CameraMove::Load` (546C40)
* **How sure:** Seen in the running original, 2026-12-26. The saves were made by a call; whether the player can save during a flight was not tried.
* **Repair:** **Corrected** by the switch `camera-save` (protect): the state goes into three spare numbers of the save, which the original reads and ignores; for older saves the normal state is taken.

<a id="ur-164"></a>
**UR-164: Closing the window while a summoned demon is there crashes** (low)

* **What happens:** Closing the window while a summoned demon is there crashes: the things of the map are deleted before their effects, and an effect that is stopped then looks for the thing its sound belongs to. Nothing is lost, because the game is ending anyway.
* **Where:** `ObjectStore::FindSlot` (4CD220), reached from `Poof_DeleteAllEffects` (50B7A0)
* **How sure:** Seen in the running original (signal at 4CD22C) and in our build, 2026-12-26; the way there was read from our build.
* **Repair:** Not corrected.

<a id="ur-165"></a>
**UR-165: "New Game" does not begin anew** (high)

* **What happens:** "New Game" in the journal does not really start over. If the game that is open is on Earth, map 14 is not loaded again: what was taken from the house stays away, so there are no clothes, no journal and no gold key. From any map the records of the people stay as they were: 119 of 352 differ from those of a first start.
* **Where:** `SaveGame::LoadFromSlot` (51DD50)
* **How sure:** Seen in the running original, 2026-12-27; from a game in Britannia the things in the house are there.
* **Repair:** **Corrected** by the switch `new-game` (protect): the program restarts itself.

<a id="ur-166"></a>
**UR-166: Somebody who leaves the loaded area while turning can crash the game** (high)

* **What happens:** When somebody leaves the loaded area while still turning (for example because a conversation stopped them), the turning process stays behind; it knows its creature only by number. If a thing that cannot move gets the number in the same moment, the turn asks for its movement control, gets 0 and reads at E8: crash at 4B5322. `Terminate` tests for 0, `Run` does not.
* **Where:** `TurnToAngleProcess::Run` (4B5290)
* **How sure:** Seen in our build in a conversation with Lucy, 2026-12-27: a ninja came, turned, and a stone circle got the number 508. The original did not crash in 44 runs of that conversation with small changes; ours crashed only on one path of events. With the number given away by hand both crash at the same instruction.
* **Repair:** **Corrected** by the switch `lost-turn` (protect): the turn ends.

<a id="ur-167"></a>
**UR-167: Somebody who strikes while the map changes crashes the game** (high)

* **What happens:** Somebody who strikes with a weapon while the map around them is being changed crashes the game: outside the loaded map nobody has a collision body, `ObjectSlot::GetOrCreateBody` returns 0, and `HitsWall` calls `CastSphere` with it: read at 4E, in 566880.
* **Where:** `NpcManager::HitsWall` (4FA670), called by `NpcManager::WeaponHit` (4F9BE0)
* **How sure:** Seen in our build when going to the football pitch and back several times, 2026-12-28 (2 of 5 longer runs); in normal play it was not seen. With an attacker put outside the map by hand the original crashes too.
* **Repair:** **Corrected** by the switch `lost-strike` (protect): without a body nothing is in the way.

<a id="ur-168"></a>
**UR-168: A game saved within 2 seconds of drinking a white potion crashes at every load** (critical)

* **What happens:** A game saved within about 2 seconds of drinking a white potion (Infernal Armor) ends the program at every load. While the armor fades in, the spell leaves its model and light to the fade process. After a load the fade attaches both again, but then its `Init` takes them from the spell once more, which has none, and `Run` sets the color of a light at address 0: crash at 4D5FFD.
* **Where:** `FadeArmorProcess::PostLoad` (641AE0), `SpellInfernalArmor::PostLoad` (6422B0)
* **How sure:** Seen in the running original with real keys and clicks (journal opened 15, 30 and 60 pictures after the potion), 2026-12-30. Cast from the spellbook the journal opens only after the armor is there, and nothing happens.
* **Repair:** **Corrected** by the switch `armor-save` (protect): the fade gives model and light to the spell, which needs them again when the potion ends.

<a id="ur-169"></a>
**UR-169: A game saved while Armageddon is being cast crashes at every load** (critical)

* **What happens:** A game saved while Armageddon is being cast, before its film, ends the program at every load. The spell writes nothing into the save, not even who casts it; after a load `Run` starts again from the beginning and plays the casting animation of nobody: crash at 5F3273.
* **Where:** `SpellArmageddon::Save` (645FB0), `SpellArmageddon::Load` (645FC0), `SpellArmageddon::Run` (645FE0)
* **How sure:** Seen in the running original, 2026-12-30: the spell started by a call, the journal opened and the game saved with real keys and clicks, the save loaded in a fresh program.
* **Repair:** **Corrected** by the switch `armageddon-save` (protect): without a caster the spell ends, and the game goes on as if it had not been cast.

<a id="ur-170"></a>
**UR-170: A game saved in the last frame before a blow lands crashes at every load** (critical)

* **What happens:** A game saved less than one picture before a blow lands ends the program at every load. Each hit adds a mark to the list of strike zones (98F328, only drawn for the programmers). `NpcManager::Shutdown` (4F5D60) sets the list to 0 at a load, and only `NpcManager::Update` (4F72F0) makes it again, after the animations have run once. If the blow lands in that first pass, `StrikeZoneDebug::AddSphere` writes to address 0 + E0: crash at 5E0E98.
* **Where:** `NpcManager::WeaponHit` (4F9BE0), `NpcManager::NaturalAttackHit` (4FA110), `NpcManager::ArrowHit` (4FA350)
* **How sure:** Found with a save editor, 2026-12-30, in a save the game had written; then made in the running original with real keys and clicks: the journal stops the world, so opening it in the last picture before a blow is enough (2 of 9 neighboring pictures in a fight with goblins). By reading, bites and arrows are the same.
* **Repair:** **Corrected** by the switch `blow-save` (protect): without the list no mark is made. Saves of this kind made before load again.

<a id="ur-171"></a>
**UR-171: A game saved while the doors of a wardrobe move crashes at every load** (critical)

* **What happens:** A game saved while the doors of a wardrobe swing ends the program at every load. Load looks for the two hinges in the model of the wardrobe, but the map that leads to the model is set again only after all processes are read: crash at 4BF7BC. `Run` looks both hinges up in every frame anyway.
* **Where:** `AnimateWardrobeProcess::Load` (5E60B0)
* **How sure:** Made in the running original.
* **Repair:** **Corrected** by the switch `wardrobe-save` (protect): Load leaves them out. Saves made before load again.

<a id="ur-172"></a>
**UR-172: A game can be saved during Time Stop, and loading it damages the scheduler** (critical)

* **What happens:** Time Stop writes nothing into a save, because saving is forbidden while it works. But choosing another spell, a scroll or an enchanted item ends "the choice of a target" even if none was open, and that allows saving again. The loaded process has the number -1, so its address is written over the run mask of the scheduler (132E77C). By reading, the world stands still after some loads; in the running original the next Time Stop crashed at 5DD610.
* **Where:** `AvatarView_EndTargeting` (436A40), `SpellTimeStop::Save` (648BD0), `ProcessTable_ReAdd` (5DD700)
* **Repair:** **Corrected** by the switch `time-stop` (protect): only an open choice allows saving again, a Time Stop that hands over to a second one gives its own ban back, and a process of this kind in a save is left out, also that of Armageddon ([UR-169](#ur-169)).

<a id="ur-173"></a>
**UR-173: A game saved while sitting or lying damages the movement of the Avatar for good** (critical)

* **What happens:** On the way to a chair or bed the height of a step is lowered from 50 to 15, and later marks for collision and animation are changed. The movement is saved with these values, but `PlayerControl`, which knows how to undo them, is not. The step height stayed 15 after the load, on the next map and in the next save, so the Avatar cannot climb steps. A save made in bed keeps the marks. Loading *during* the walk to a chair crashed at 52487C in one run: the end of the walk reaches for the Avatar, who is no longer at the controls.
* **Where:** `PlayerControl::WalkToSeat` (523EE0), `PlayerControl::WalkToBed` (524B80), `PlayerControl::EndSitting` (5247F0)
* **How sure:** Made in the running original.
* **Repair:** **Corrected** by the switch `chair-save` (protect): the Avatar stands up before saving and loading, and older saves are mended while loading.

<a id="ur-174"></a>
**UR-174: A game saved within 5 seconds of a purple potion leaves the Avatar invulnerable** (high)

* **What happens:** The process of the purple potion is not saved, but its mark on the Avatar is. After the load nothing takes the mark away: still there 13 seconds later in the running original.
* **Where:** `InvulnerabilityProcess::InvulnerabilityProcess` (63AD90)
* **Repair:** **Corrected** by the switch `potion-save` (protect): the mark is cleared after loading, also in older saves.

<a id="ur-175"></a>
**UR-175: Invisibility can stay for good after a map change or a load** (high)

* **What happens:** The end of the spell makes the caster visible only if a member is not 0, and the constructor for loading never sets it. The same constructor is used after every map change. In the running original the Avatar stayed invisible with new memory at 0, and became visible with new memory filled with other values.
* **Where:** `SpellInvis::SpellInvis` (63E850), `SpellInvis::Terminate` (63E910)
* **Repair:** **Corrected** by the switch `invisibility` (protect). A save in which it has already happened is not mended; casting the spell again and letting it end should clear it.

<a id="ur-176"></a>
**UR-176: Changing the map with a locked target can crash** (high)

* **What happens:** A map change removes the Avatar first, and without the Avatar the lock on the target is not taken away. On the new map the Avatar turns to a creature with that number: crash at 43DD73 if there is none.
* **Where:** `NpcManager::RemoveAI` (4F7010), `NpcManager::LockNextTarget` (4F9340), `AI_Base::FaceNpc` (43DD60)
* **How sure:** Made in the running original. The switch `next-target` hid this, but is off by default.
* **Repair:** **Corrected** by the switch `lock-map-change` (protect).

<a id="ur-177"></a>
**UR-177: Two Light spells and a map change crash** (high)

* **What happens:** A second Light (one from a scroll, one from the book, in either order) takes over the light of the first, but not the pointer to its effect, and the map change uses that pointer: crash at 5B37D6.
* **Where:** `SpellLight::Init` (6513A0), `SpellLight::SaveForMapChange` (651D10)
* **How sure:** Made in the running original.
* **Repair:** **Corrected** by the switch `two-lights` (protect): the effect is looked up again.

<a id="ur-178"></a>
**UR-178: Infernal Armor cast while a white potion works can crash when it ends** (high)

* **What happens:** The second armor skips the step that stores model and light, and never sets these pointers. When it ends, the fading uses them: crash at 4D5FFD in the running original with new memory filled with 205; with new memory at 0 not tried.
* **Where:** `SpellInfernalArmor::SpellInfernalArmor` (641E70), `SpellInfernalArmor::Terminate` (6423E0)
* **Repair:** **Corrected** by the switch `two-armors` (protect): the armor that ends first hands model and light on.

<a id="ur-179"></a>
**UR-179: Loading after the Chest of the Troll was worn, then changing armor or map, crashes** (high)

* **What happens:** The chest keeps the address of its healing process (837F08). A load deletes the process, but not the address, and the next change of armor or map ends the deleted process: crash at 413B6E.
* **Where:** `Avatar_EquipArmor` (413A50)
* **How sure:** Made in the running original.
* **Repair:** **Corrected** by the switch `troll-chest` (protect). Not corrected: every second change of armor or map switches the healing off.

<a id="ur-180"></a>
**UR-180: Loading while lying in bed leaves the game 200 times too fast** (high)

* **What happens:** Lying down sets the factor of the clock (7876F8) to 200, and only getting up sets it back. A load clears the state of the bed, but not the factor.
* **Where:** `PlayerControl::LieDown` (524D80)
* **How sure:** The factor was set by hand in the running original and was still 200 after a load.
* **Repair:** **Corrected** by the switch `bed-speed` (protect).

<a id="ur-181"></a>
**UR-181: If the temporary file cannot be written, saving deletes the older save** (critical)

* **What happens:** The game writes u9gameN.tmp, removes u9gameN.sav and renames the first to the second. If the first cannot be opened (locked or write-protected), it goes on all the same, and the good save is gone.
* **Where:** `SaveGame::SaveToSlot` (51D250)
* **How sure:** Made in the running original.
* **Repair:** **Corrected** by the switch `save-error` ([UR-017](#ur-017), protect): the older save stays and the game tells the player.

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
| A game saved while poisoned, or while a creeper plant grows, never loads (`PoisonCamCon::Load` (507DA0), `CreeperGrowProcess::Load` (442150)) | Usually it does; see [UR-003](#ur-003) for what really happens. The time for the plant is about one second. |
| Without an options entry the game starts Glide and crashes (`GlideRasterizer::Initialize` (59F4D0)) | The shipped options file names DirectX 7. Kept as low. |
| A saved creature outside the area shifts the whole file | Saving writes only the creatures of the loaded area. Kept as low. |
| Faults above 200 or 250 frames per second hit every fast computer | The clock limits the frame rate, see [section 3](#3-limits). |
| The chest left by a mimic vanishes after 30 s; resting heals only on one map | The code does this, but it looks like design. |
| Vassgralem gets a flag number as his next state, 0x162 (`VassgralemConversationProcess::Run` (6981C0)), once UR-060 | 0x162 is 354, and the conversation has a state 354 with six lines and a menu. The conversation goes on normally. |
| Zooming in has no limit (`KeyCommand_ZoomIn` (433690)), once UR-072 | The function that sets the angle of view, `Camera::SetFieldOfView` (55EC20), keeps it between 20 and 160 degrees. |

## 8. Fragile spots of the reconstruction

This section is about the recovered source, not about the original. It compiles to the same machine code, but matching bytes do not prove that the original text looked like this. The places below were shaped to please the compiler, or their meaning is not certain.

### 8.1 Places that were shaped for the compiler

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

* Meanings of fields and flags come from their use.
* The 16 numbers at +17C of a creature are damage factors by weapon class and attack mode (`ClassModeMatrix::Get` (414330), used by `NpcManager::ApplyMeleeDamage` (4F79D0)). All are 1.0, because the function that should fill them, `Combat_LoadClassModeMatrix` (4143C0), is empty.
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
| Crashes and lost saved games | on | UR-001, UR-002, UR-003, UR-017, UR-157, UR-161, UR-162, UR-163, UR-165, UR-166, UR-167, UR-168, UR-169, UR-170, UR-171, UR-172, UR-173, UR-174, UR-175, UR-176, UR-177, UR-178, UR-179, UR-180, UR-181 |
| Clearly not intended | off | UR-005, UR-006, UR-007, UR-012, UR-015, UR-160 |
| Changes how hard the game is | off | UR-004, UR-008, UR-009 |

For players of the original: do not save while silver serpent venom works, and better not while poisoned.

For anybody who repairs the program:

1. **Protect saved games first**, then the faults with a large effect; both are in the table above.
2. **Evening hours** ([UR-014](#ur-014)) have no switch yet.
3. **Decide about balance on purpose.** Shields that do not block, the ice hound and drowning are part of how hard the game feels. A port should keep the original behaviour as an option.
4. **Repair by cause**, with the list of [section 6](#6-systematic-causes): one helper for "angle plus random turn", one for "timer has ended", one for "damage from a property", and a debug check when the object of a deleted reference is used.
5. **Test in the game** what is only *likely* or *possible* here. The quickest tests: stand in the second half of a double door; try to put something into a chest.
6. **Before any modern build**: work through [8.4](#84-what-a-port-or-a-modern-compiler-must-watch), unite the copied types, then remove padding and false `volatile`.
