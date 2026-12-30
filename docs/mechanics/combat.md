# Combat: a fight from start to end

How a fight works in Ultima IX: Ascension, read out of `u9.exe`. It follows one fight in order: somebody notices you, picks you as target, swings, the blow is tested, the damage is worked out, and the victim reacts.

**Most of this was not tried in the running game**; where something was, the text says so. Tags: **[H]** read directly in the code or data at the address given; **[M]** read, but the meaning is inferred; **[L]** a guess. A paragraph with one tag at its end carries it for all its sentences.

The layout of the tables is in the [research notes](../EXE-RESEARCH.md#1-combat). The numbers of the natural attacks are in [enemy-ai.md](enemy-ai.md), those of the armour in [avatar-progression.md](avatar-progression.md#6-armour); there is no full table of the weapons yet. What single creatures do is in [enemy-ai.md](enemy-ai.md), spells are in [spells.md](spells.md), and the Avatar's growth is in [avatar-progression.md](avatar-progression.md).

## Contents

1. [The short version](#1-the-short-version)
2. [Notice and choice of target](#2-notice-and-choice-of-target)
3. [Weapon classes and attack modes](#3-weapon-classes-and-attack-modes)
4. [When a blow counts](#4-when-a-blow-counts)
5. [Blocking](#5-blocking)
6. [The damage formula](#6-the-damage-formula)
7. [One blow with numbers](#7-one-blow-with-numbers)
8. [Special effects of weapons](#8-special-effects-of-weapons)
9. [How the victim reacts](#9-how-the-victim-reacts)
10. [Bows, arrows and explosions](#10-bows-arrows-and-explosions)
11. [Damage from the surroundings](#11-damage-from-the-surroundings)
12. [Poison and healing](#12-poison-and-healing)
13. [Death and return](#13-death-and-return)
14. [Calling for help](#14-calling-for-help)
15. [Target lock](#15-target-lock)
16. [Combat music](#16-combat-music)
17. [Damage to objects](#17-damage-to-objects)
18. [Corrections to the research notes](#18-corrections-to-the-research-notes)

Words used below:

* **Record**: the 316 bytes the game keeps for each character. "Record +0x26" is byte 0x26 of it.
* **Kind**: a number in the record (+0x44) that says which behaviour a creature has.
* **Mode**: which of the four attacks of a weapon is used, 0 to 3.
* **Special**: a number attached to an attack that adds an effect such as a knock-down.
* **random(a, b)**: a whole number from a to b, all about equally likely (`Random_Range`, 5E88A0).
* **Unit**: the length unit of the maps.

## 1. The short version

* There is **no roll to hit**. If the weapon touches the enemy at the right moment of the animation, it hits.
* Damage is the weapon's roll, times the enemy's weakness or resistance, plus strength, minus a random part of the armour.
* A shield is meant to block a fixed percentage of blows while the block is held, but because of a fault it almost never does ([section 5](#5-blocking)). Arrows cannot be blocked.
* Dexterity does nothing in the damage formula. It is needed to learn weapon skills.
* Rolling the highest damage of a weapon is a "critical" hit. It adds no damage; it only makes the victim flinch for certain.
* After a hit, a few characters (32 of 352) cannot be hurt again for up to a second. The Avatar has a full second.

## 2. Notice and choice of target

A creature looks for enemies within its notice range (record +0x54). It needs a clear line of sight. Inside an inner part of that range it notices them in any direction; further out they must also be in its field of view. `AI_Base::NoticeEnemies` (43EAB0) [H]

It makes a list of the enemies in range (`AI_Base::BuildCandidateList`, 43CD30) and gives each a score, which starts as the distance. Lower is better. `AI_Base::WeightCandidates` (43CE60) [H]

| Situation | Score is multiplied by |
|---|---|
| the candidate has attacked me | 0.5 |
| the candidate is already fighting me | 0.075 |
| the candidate is my present target | 0.5 |

The lowest score wins (`AI_Base::SelectTarget`, 43CF30). So a creature strongly prefers whoever it is already fighting. Characters who are not monsters only fight those who attacked or engaged them first. [H]

[enemy-ai.md](enemy-ai.md) has the ranges and the exceptions of single creatures.

## 3. Weapon classes and attack modes

The Avatar attacks only on foot and with the weapon drawn. The keys held during the click choose the mode: none = 0, Alt = 1, Ctrl = 2, both = 3. The mode is limited by the skill with that kind of weapon, so skill 0 allows only the plain attack. `PlayerControl::StartAttack` (5B12C0) [H]

| Class | Mode 0 | Mode 1 | Mode 2 | Mode 3 |
|---|---|---|---|---|
| 0 bare hands | blunt | blunt, push back | blunt, stun | no attack (a movement of the Avatar) |
| 1 one-handed | slash | thrust | thrust | shield bash: blunt, push back |
| 2 two-handed | thrust | thrust | thrust, special 7 | thrust, cannot be blocked |
| 3 staff | blunt, stun | blunt, push back | blunt, knock-down, cannot be blocked | no attack |
| 4 bow | arrow | three arrows | flame arrow | mana arrow |

Some of these are not what one would expect: [H]

* **The shield bash uses the shield's numbers.** Its damage is the shield's block range: 50 to 80 with a Round Shield, 70 to 100 with a Kite Shield. That is more than most swords do. It needs a shield and one-handed skill 3. (`AI_Avatar::TryAttack` (417BF0), `NpcManager::ApplyMeleeDamage` (4F79D0))
* **Mode 1 of a staff ignores the staff.** It is a kick with damage 1 to 8 plus the strength bonus (natural attack 13), whatever staff is held. The effects of a magic staff do not work with it. (`AI_Humanoid::OnAnimEvent`, 4BAD10)
* **Two-handed axes and hammers thrust.** Every two-handed attack counts as thrust, including that of the Warhammer. The one exception is mode 0 of the Sword of Lightning: slash and lightning.
* **Magic weapons have rows of their own** (table 0x79FA00), which replace the row of the class (`AttackMode_GetFlags`, `AttackMode_GetSpecial`). The Glass Sword thrusts in every mode. The Staff of the Dead and the Crook of Charming have only their own special effect ([section 8](#8-special-effects-of-weapons)): they do not stun with mode 0 or knock down with mode 2. The Sword of Lightning lacks special effect 7.

**Bare hands** depend only on strength, and it counts twice: once in the base damage (punch 2, 4, 6, 8 for strength 0 to 3; kick 3, 6, 9, 12; headbutt 4, 8, 12, 16) and again as the strength bonus of [section 6](#6-the-damage-formula) (0, 2, 4, 8). Before armour, against a victim with a blunt multiplier of 1.0, that makes punch 2, 6, 10, 16; kick 3, 8, 13, 20; headbutt 4, 10, 16, 24. The victim's multiplier changes only the base damage, not the bonus. `NpcManager::ApplyNaturalDamage` (4F82F0), `AI_Avatar::GetDamageBonus` (418590) [H]

**Holding a swing.** While the attack button stays down, the swing stops at its highest point (`AI_Avatar::OnAnimLoop`, 416B40). The option `AttackHoldDuration` sets the limit; the shipped file has 2000 ms. The swing can also be taken back, which plays the animation backwards (`AI_Avatar::RetractAttack`, 417880). Holding it adds no damage. [H]

**Aiming.** With the plain attack the Avatar bends up to 45 degrees towards an enemy near the crosshair. The code also tries to ask for "within 45 degrees in front", but compares an angle in radians with 45, so that test always passes. `AI_Avatar::GetAimPitch` (4181D0) [H]

## 4. When a blow counts

Animations carry **events**: numbers attached to a moment of the movement. Damage is tested at such an event and not when the swing starts (`AI_Humanoid::OnAnimEvent` (4BAD10) for humanoids). Other events draw the weapon trail, play the swing sound, move the weapon between sheath and hand, take an arrow or let it fly. [H]

At the event the game places a ball in the world:

* **Weapon** (`NpcManager::WeaponHit`, 4F9BE0): the ball sits on the line of the weapon, at the distance "reach", with the weapon's radius times the size of the attacker. The big brutes (kind 41) get double the radius.
* **Natural attack** (`NpcManager::NaturalAttackHit`, 4FA110): the ball sits at a bone, for example the jaw or a claw.

Everyone the ball touches is hit, so one swing can hit several enemies. `NpcManager::FindNpcsInSphere` (4FA7C0) decides who is touched: the horizontal distance minus the victim's body radius must not exceed the radius of the ball, and the heights must overlap (every victim counts as at least 50 units tall). It skips the dead, those in a conversation, and those already hit by this swing. [H]

There are no head or leg hits: a body has one zone. Which side the blow comes from matters only for blocking.

**Walls do not stop a blow.** If the Avatar hits nobody, the game tests for a wall, but only to play a clang (`NpcManager::HitsWall`, 4FA670). [H]

**One exception:** Lothar (character 306) can only be hit with the sword Gringolet. `NpcManager::WeaponHit` (4F9BE0) [H]

**Friends.** A creature cannot hurt those it counts as friends (`AI_Base::IsFriendly`, 43E200). The Avatar can hurt everybody. An attack also ends the Avatar's invisibility (`AI_Avatar::CancelInvisibility`, 416E20). [H]

## 5. Blocking

A block has three conditions: the victim is blocking at this moment, the attack can be blocked at all, and the blow comes from the front (`AI_Base::BlocksWeaponAttack` (43DD00), `AI_Base::BlocksNaturalAttack` (43DD30)). Humanoids also need a shield and a lucky roll (`AI_Humanoid::BlocksWeaponAttack` (4B8CF0), `AI_Humanoid::BlocksNaturalAttack` (4B8E30)). [H]

The chance is the average of the shield's two numbers, in percent:

| Shield | Chance |
|---|---|
| Buckler | 25 % |
| Kiran Shield | 30 % |
| Mage Shield | 40 % |
| Shield | 45 % |
| Round Shield | 65 % |
| Kite Shield | 85 % |

The Avatar blocks as long as the key is held (`KeyCommand_Defend`, 5B2040). [H]

**A fault: front is almost never true.** For a blow by another character the side is worked out with the rotation of the *attacker* and not of the victim (`NpcManager::GetSideOfNpc` (4F8D10)). The stored rotation of a character is its heading plus 180 degrees, so an attacker who looks at his victim always counts as standing behind it. A raised shield therefore stops a blow only if the attacker looks away from the victim. Tried in our clang build on 2026-12-25: 0 of 30 blows from the front blocked. The chances in the table above count only when this fault is repaired. The sister function for damage from a point (`NpcManager::GetSideOfPoint`, 4F8E70) uses the victim's rotation and gives the right side. [H]

**What cannot be blocked:** arrows; two-handed mode 3; staff mode 2; and most natural attacks. Only the natural rows 0, 2, 7, 13, 18, 19, 20 and 21 can be blocked (table 0x785AB8). [H]

**A successful block** cancels the damage, breaks off the attacker's swing (`AI_Humanoid::OnAttackBlocked`, 4BACB0) and pushes the blocker back. [H]

**Staff fighters** (kind 40) also play a block, for 0.7 to 1.3 seconds (`AI_Ninja::StartBlock`, 4EFD10). The test still asks for a shield, so without one this block never stops a blow. [M]

## 6. The damage formula

There are four damage functions:

| Function | For |
|---|---|
| `NpcManager::ApplyMeleeDamage` (4F79D0) | weapons in the hand |
| `NpcManager::ApplyNaturalDamage` (4F82F0) | fists, claws, bites |
| `NpcManager::ApplyBowDamage` (4F86B0) | normal arrows |
| `NpcManager::ApplyEnvironmentDamage` (4F89E0) | spells, fire, traps, falls, explosions |

The order for a weapon in the hand is this. `NpcManager::ApplyMeleeDamage` (4F79D0) [H]

1. **No damage at all** if the victim is the Avatar on map 14, the map where the game starts. All four functions have this rule.
2. **Friends** are spared, unless the Avatar strikes.
3. **Roll**: random(weapon minimum, weapon maximum). If the attacker has its own damage range (property 0x76), that replaces the weapon.
4. **Times the multiplier** of the victim's kind for the type of damage (see below). Fractions are cut off.
5. **Plus strength**, only for the Avatar: 0, 2, 4 or 8 for strength 0 to 3, and 5 more with the Gauntlets of Fury (`AI_Avatar::GetDamageBonus`, 418590).
6. **Times 1.1** if the attacker has drunk serpent venom.
7. **Minus defence.** For the Avatar: a random value for each piece of armour (`Avatar_RollArmorDefense`, 413CA0), plus a tenth of a roll of the shield (`Avatar_GetShieldDefense`, 5B6830). For others: random(0, record +0x26), or their own range (property 0x77).
8. **Block test.** A block ends everything here.
9. **An invulnerable victim** takes 0.
10. **Special effects** of the weapon.
11. **Hit points fall** if the result is above 0.
12. The victim calls for help, then reacts or dies.

Strength is added *after* the multiplier. Against a victim that resists the weapon, strength is a large part of the damage.

The other functions differ as follows. [H]

| | Weapon | Natural | Arrow | Surroundings |
|---|---|---|---|---|
| Strength of the Avatar | yes | yes, and also in the base damage of bare hands | no | no |
| Serpent venom × 1.1 | yes | yes | no | no |
| Block | yes | some rows | no | no |
| Multiplier and armour | yes | yes | yes | only if the source asks for it |

### Damage types and resistance

Each kind of creature has eleven multipliers, one for each damage type (table 0x84E598, filled by `CombatMult_BuildTable` (44A040)). 1.0 is normal, 2.0 double, 0 immune. The types known are slash, blunt, thrust, arrow, fire, cold, magic and lightning.

If an attack has two types, the multipliers are multiplied with each other. Zeros are left out of that product; only if all are zero is the victim immune. So a creature immune to fire still takes full slash damage from the Flaming Sword. `CombatMult::ApplyMultiplier` (449F10) [H]

Skeletons (kind 22) are a clear example: slash 0.25, blunt 2.0, thrust 0.5, arrow 0. Normal arrows do nothing to them.

The Avatar's own row is all 1.0. Intelligence and the Mage Shield should lower some of these values, but that is mostly lost when a game is loaded: see [avatar-progression.md](avatar-progression.md#4-intelligence-as-protection-and-why-it-gets-lost).

### Protection after a hit

A hit makes the victim invulnerable for a time given in its record (+0xAC). A blocked or harmless hit does so too. `AI_Base::OnHit` (43F410) [H]

| Who | Time |
|---|---|
| Avatar and 28 others, among them the generic Bandit, Brute and Goblin Grunt | 1000 ms |
| Liche | 500 ms |
| Blue Dragon | 200 ms |
| Batista | 4 ms |
| the other 320 | 0, so only until the next frame |

## 7. One blow with numbers

**The Avatar strikes.** Strength 2 (+4), Longsword (40 to 60), plain attack = slash. The roll is 50.

| Step | Goblin Grunt | Skeleton |
|---|---|---|
| Roll | 50 | 50 |
| × slash multiplier | × 1.0 = 50 | × 0.25 = 12 |
| + strength 2 | 54 | 16 |
| − random(0, defence) | defence 6, roll 3: 51 | defence 5, roll 2: 14 |
| Hit points | 30: dead | 60: 46 left |

The same Avatar against the same Skeleton (defence roll 2) with other attacks:

| Attack | Sum | Damage |
|---|---|---|
| Longsword, Alt = thrust, roll 50 | 50 × 0.5 + 4 − 2 | 27 |
| Shepherd's crook (30 to 40), blunt, roll 35 | 35 × 2 + 4 − 2 | 72 |
| Bash with a Round Shield, roll 65 | 65 × 2 + 4 − 2 | 132 |
| normal arrow | × 0 | 0 |
| flame arrow, mana arrow | fixed damage, resistance ignored | 30, 45 |

With the Gauntlets of Fury each melee line rises by 5. With serpent venom the sum before defence is multiplied by 1.1: the first slash gives (12 + 4) × 1.1 = 17 instead of 16.

**The Skeleton strikes back** with a Broadsword (35 to 45), roll 40. The Avatar's multiplier is 1.0.

| The Avatar wears | Average defence | Damage |
|---|---|---|
| nothing | 0 | 40 |
| full leather | about 7 | 33 |
| full plate | about 27 | 13 |
| full plate and Kite Shield | about 27 + 8 | 5 |
| the same, block key held | 85 % chance of a block as meant; almost none because of the fault in section 5 | 0, or 5 |

An Avatar without any strength has 30 hit points. Without armour, one such blow kills.

## 8. Special effects of weapons

| Special | Used by | Effect |
|---|---|---|
| 4 | several bites and claws | poison, random(0, damage) points |
| 5 | staff mode 2 | knock-down |
| 6 | shield bash, staff kick, fist mode 1 | push back |
| 7 | two-handed mode 2 | only the crab Crusty reacts: it flips over (`AI_Crusty::OnHit`, 442830) |
| 8 | War Bow of Blood | nothing reads it |
| 11 | staff mode 0, fist mode 2 | stun for 3 seconds; also shuts a Wyrmguard down (`AI_Wyrmguard::OnHit`, 5B5CF0) |
| 12 | Flaming Sword | flames, visual only |
| 13 | Gringolet, Staff of the Dead | +10 damage against undead and demons |
| 14 | one natural attack | takes mana instead of hit points |
| 15 | Crook of Charming | 1 in 5: casts Charm |
| 16 | Sword of Lightning | lightning, visual only |
| 17 | Sword of Frost | 1 in 5: casts Freeze |
| 18 | Glass Sword | 500 damage once, then it is a broken sword with damage 1 |

All in `NpcManager::ApplyMeleeDamage` (4F79D0) unless an address is given. [H]

* The +10 of special 13 is added after the armour and *after* the test for invulnerability. So Gringolet and the Staff of the Dead do 10 damage even to an undead that is invulnerable or still protected by an earlier hit. [H]
* The fire, cold or lightning of a magic sword is a second damage type. It changes the damage only through the multiplier of the victim.

**The Guardian** (character 160) is invulnerable and sends the Avatar's blows back. The Avatar takes the damage of the blow, with nothing taken off for the defence of the Guardian, but always keeps at least 1 hit point. `AI_Avatar::QueueDamage` (417F70), `AI_Avatar::ApplyQueuedDamage` (417FC0) [H]

## 9. How the victim reacts

These are the reactions of humanoids (`AI_Humanoid::OnHit`, 4BA7C0). A humanoid that is still reacting, drawing or putting away a weapon, or shooting a bow ignores them. [H]

| Reaction | What happens |
|---|---|
| Flinch | after a normal hit, about half the time; always after a critical hit, and always until the Avatar has hit this victim once in the present fight |
| Push back | moved back by two body radii |
| Knock-down | falls, stunned for 1000 ms |
| Stun | can do nothing for 3000 ms |

* A second stun does not lengthen the first (`AI_Base::Stun`, 43DCA0). [H]
* A stunned Avatar can do nothing until the time is over (`AI_Avatar::Update`, 417150). [H]
* A hit breaks the spell the Avatar is casting (`AI_Avatar::OnHit`, 4176B0). It breaks a mage's spell too, and the mage waits 2 to 4 seconds before the next (`AI_Mage::OnHit`, 4DD3D0). [H]
* Every hit by a brute knocks a humanoid down (`AI_Brute::OnHitLanded`, 42F8C0). [H]
* Hitting one of 164 peaceful characters (Lord British, Iolo, townspeople) costs the Avatar 1 current and 1 maximum mana per hit. This is the game's punishment for attacking innocents (`AI_Avatar::OnHitLanded`, 417020). [H]

## 10. Bows, arrows and explosions

`AI_Humanoid::ShootArrow` (4B9520) lets the arrow fly. [H]

* **Range** is the smaller of the bow's range and (strength + 1) × 1000 units. A strong bow is wasted on a weak Avatar: with strength 0 every bow reaches 1000 units.
* An arrow flies straight at 1.28 units per ms and does not drop (`Arrow_Projectile::Run`, 517480).
* It sticks in a body for 9 seconds and in other things for 30 seconds.
* The War Bow of Blood costs the shooter 2 hit points a shot, as long as more than 2 are left.

| Mode | Arrow | Cost | Direct damage | Explosion |
|---|---|---|---|---|
| 0 | normal | 1 arrow | the bow's | none |
| 1 | three, spread out | 3 arrows | the bow's | none |
| 2 | flame | 1 arrow and an oil flask; without a flask a normal arrow flies | 30 fire and blunt | 30, radius 64 |
| 3 | mana | 1 arrow and 20 mana, 10 with Iolo's bow. You need more than that: if nothing is left over, the mana is gone and a normal arrow flies | 45 | 45, radius 128 |

* The direct damage of flame and mana arrows ignores armour and resistance. That of the explosion does not. (`NpcManager::ArrowHit` (4FA350), `Arrow_ExplodeFire` (517040), `Arrow_ExplodeMana` (517160)) [H]
* The explosion spares nobody, not even the shooter. [H]
* The victim of the direct hit normally takes nothing from the explosion: the protection after a hit has already begun. [M]
* The Arms of the Magi (one piece of armour) cut the mana price to a quarter, but never below 1 (`SpellManager::SpendMana`, 5F0ED0). [H]

## 11. Damage from the surroundings

Fire, traps, spells, falls and drowning go through `NpcRecord::TakeEnvironmentDamage` (4F3660) to `NpcManager::ApplyEnvironmentDamage` (4F89E0). The dead are skipped, and so is the Avatar while an open window pauses the game. [H]

The source says whether resistance and armour count. Area spells, explosions, fire and spikes ask for it; falling, drowning and poison do not. Damage of the pure "magic" type (0x100) causes no flinch and gives no protection afterwards. That is why drowning can hurt in every frame. [H]

| Source | Damage | Function |
|---|---|---|
| Fire | 10 every 1000 ms | `FireDamageProcess::Run` (5EBB10) |
| Spikes | 10, or the value set on the object | `Usecode_TouchSpike` (5EB470) |
| Fall | 0 to 30 by landing speed | `AvatarMovementCon::FinishMove` (419460) |
| Drowning, poisonous water | see [avatar-progression.md](avatar-progression.md#8-breath-water-and-falls) | `AvatarMovementCon::Run` (418B80) |

## 12. Poison and healing

**Poison** is a pool of points. It costs **1 hit point every 8 seconds** until the store is empty. New poison is added, but the store never holds more than the present hit points. Armour does not help, and it can kill. It stops while a window pauses the game. `NpcManager::ApplyPoison` (4F9850), `NpcManager::CurePoison` (4F9900), `NpcManager::UpdatePoison` (4F9920) [H]

**Healing** does not come by itself: I found no natural recovery of hit points or mana. [M] The ways found are these.

| Source | Hit points |
|---|---|
| Clean bandage | 5 to 10 (`Usecode_UseBandages`, 5E8CA0) |
| Dirty bandage | 1 |
| Food and drink | 1 to 5 (`Usecode_EatFood` (5E8D40), `Usecode_DrinkAlcohol` (5E8E70)) |
| Light Heal (`SpellLightHeal::Run`, 6522E0), Yellow Potion | 30 |
| Full Heal (`SpellFullHeal::Run`, 64BEB0), Serpentwyne | all |
| Phillipa in Moonglow, free | up to 255 (`ConversationProcess::HealNpc`, 61B050) |
| Shrine | all, also all mana, and ends poison (`ManaRecoverRitual::Run`, 65D580) |
| Chest of the Troll | 1 every 10 seconds, but because of a fault only at times: see [avatar-progression.md](avatar-progression.md#6-armour) (`BreastplateOfRegeneration::Run`, 414220) |
| Any bed on Britannia (map 9), after 8 game hours, at most once in 24 | all, also all mana (`PlayerControl::RestInBed`, 525000) |

## 13. Death and return

* **A creature** gets the "dead" flag (record +0x48, 0x20), drops what it carries and may leave loot. `AI_Base::OnDeath` (43F0F0), `Loot_DropForCreature` (546610) [H]
* **The Avatar** falls, and after 10 seconds the menu to load a game opens. `AI_Avatar::OnDeath` (417940), `AvatarDeathProcess::Run` (4186D0) [H]
* After a kill the Avatar gives a cry of victory one time in four. `AI_Avatar::OnKill` (417B00) [H]
* The program contains a function that revives a character (`NpcRecord::Resurrect`, 4F3600), but nothing calls it. [H]
* Some do come back by their own rules: skeletons put themselves together again (`SkeletonReform::SkeletonReform` (526DE0), `SkeletonReform::Run` (527210)), and zombies can split (`AI_Zombie::SplitIntoParts`, 5C14B0). [H]
* Shamino's return is a story ritual with bell, book and candle, all within 400 units. `Usecode_UseBookOfTruth` (65A490) [H]

## 14. Calling for help

Every hit makes the victim call for help, up to four times its own notice range, or 4000 units if it has none. `NpcManager::CallForHelp` (4FACF0) [H]

Who answers:

* **Always**: friends with the same group number; or, if neither has a group, those of the same type or kind.
* **For a peaceful character** guards come too. Other peaceful victims do not call at all (see [enemy-ai.md](enemy-ai.md#calling-for-help)).

## 15. Target lock

The lock needs a drawn weapon. It sorts the enemies in range by distance and takes the nearest; if that one cannot be seen, nothing happens, even if another is in plain view. Pressing again takes the next one further away. It must be visible and within the view distance less 100 units; if it is not, the lock ends, and those behind it are not tried ([UR-007](../CODE_REVIEW.md#ur-007)). After the last one the lock ends. The code was meant to jump back to the first, but that part never works. `NpcManager::LockNextTarget` (4F9340), `NpcManager::LockTarget` (4F9020) [H] for the order, [M] for the distance limit.

## 16. Combat music

The music follows the most dangerous enemy that is fighting within 750 units. `NpcManager::UpdateCombatMusic` (4FA9F0) [H]

| Level | Enemies |
|---|---|
| 1 | common creatures, such as goblins (by kind) |
| 2 | armed people and mages (by kind) |
| 3 | gargoyles (kinds 9 and 10) and one castle guard (character 154) |
| 4 | undead and demons (record +0xC4, 0x200) |
| 5 | very dangerous enemies (record +0xC4, 0x10), such as brutes |
| 6 | the Guardian |

When nobody is left on the Avatar's list of opponents, the music fades out over 3 seconds. If opponents are still on the list, but none fights within 750 units, it first plays on for 7 seconds. [H]

## 17. Damage to objects

A weapon also strikes objects inside its ball (`Damage_Area`, 623050), with at most 255 damage. [H]

* **Durability** is a number on the object or its type; 255 cannot be broken. The default handler only lowers it when the damage is *smaller* than what is left. A bigger blow does nothing at all, and nothing ever breaks there. `Usecode_DefaultDamage` (623B60) [H]
* **Crates and barrels** have their own handler and break at any damage of the right type, however small. `Usecode_BreakContainer` (658BE0) [H]
* **Webs** lose one step for each hit. `Usecode_DamageCobweb` (5E9DA0) [H]
* **Explosions** reach four times their power, at most 480 units, and get weaker with distance. A second part within three quarters of the radius is cut to a signed byte, so large explosions give erratic values there. `Explosion_Apply` (6234E0) [H]

## 18. Corrections to the research notes

These concern section 1 of [EXE-RESEARCH.md](../EXE-RESEARCH.md#1-combat) and its live observations. All were read in the code.

| The notes say | The code says | Where |
|---|---|---|
| No damage to the Avatar in a "no-combat mode"; the meaning of the test is unknown | The number compared is the current map, and the constant at 0x7494D8 is 14: the Avatar takes no damage on **map 14**, the start map | `NpcManager::ApplyMeleeDamage` (4F79D0) |
| Poison adds random(0, damage) "over 8 s" | It takes **1 hit point every 8 seconds** until the points are used up | `NpcManager::ApplyPoison` (4F9850), `NpcManager::UpdatePoison` (4F9920) |
| Record +0x48, 0x20 = immune to environment damage | It is the **dead** flag, set at death; the dead are skipped | `AI_Base::OnDeath` (43F0F0), `NpcManager::ApplyEnvironmentDamage` (4F89E0) |
| Record +0xC4, 0x400 = damage × 1.1, which no record has | True for the file, but **serpent venom sets it** while it works | `SerpVenomEffect::Init` (638840), `SerpVenomEffect::~SerpVenomEffect` (6386F0) |
| Record +0xC4 bit 2 = invulnerable | It is the **short protection after a hit**; the lasting one is +0x48 bit 0 | `AI_Base::OnHit` (43F410), `AI_Base::TickHitProtection` (43FA30) |
| Specials 5 to 8 and 11 are not read by damage code | They are passed on to the victim: 5, 6 and 11 are read by humanoids, 7 by Crusty, 11 also by the Wyrmguard. Only 8 is unread | `AI_Humanoid::OnHit` (4BA7C0), `AI_Crusty::OnHit` (442830), `AI_Wyrmguard::OnHit` (5B5CF0) |
| Special 13 adds 10 | Right, but after armour and after the invulnerability test, so it always counts | `NpcManager::ApplyMeleeDamage` (4F79D0) |
| Order: defence, block, invulnerable | Right; a *block* also pushes the blocker back and starts the protection | `NpcManager::ApplyMeleeDamage` (4F79D0) |
| 0x4F97B0 runs every frame while a creature fights | It sends an idle character into the fight and does nothing if it already fights | `NpcManager::SendIdleNpcToCombat` (4F97B0) |
| Table 0x79FE28, purpose unknown | Settings of the weapon trail | `WeaponTrailTable_CopyRecord` (5B61E0) |
| What 0x5B7220 changes is open (script command 3E) | It puts a **whole armour set** on the Avatar | `Avatar_WearArmorSet` (5B7220) |

Additions the notes do not have:

* Mode 1 of a staff uses natural row 13 and not the numbers of the staff. `AI_Humanoid::OnAnimEvent` (4BAD10)
* The numbers of a shield are also the damage of its bash. `NpcManager::ApplyMeleeDamage` (4F79D0)
* The side of a blow is worked out from the attacker's rotation, so blocks almost never work. `NpcManager::GetSideOfNpc` (4F8D10)
* Arrows are never tested for a block. `NpcManager::ApplyBowDamage` (4F86B0)
