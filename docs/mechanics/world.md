# The world: time, weather, water, falling and moving things

What the world of Ultima IX does by itself, and what it does to the Avatar. Movement of people is in
[npc-movement.md](npc-movement.md), their daily life in [npc-schedules.md](npc-schedules.md).

**How this was found.** All of it comes from reading the decompiled code of `u9.exe`. Most of it was not tried in the
running game. Tags: **[H]** read directly at the address given, **[M]** read, but the meaning is inferred, **[L]** a
guess. A statement without a tag that names its function is [H]. Addresses are hexadecimal. Distances are world units:
128 units are one terrain tile, 64 are meant as one metre. Times are real time unless the text says game time.

## 1. Clock and calendar

| Game time | Clock units | Real time |
|---|---|---|
| 1 second | 150 | 0.15 s |
| 1 minute | 9,000 | 9 s |
| 1 hour | 540,000 | 9 min |
| 1 day | 12,960,000 | 3 h 36 min |

- One clock unit is one millisecond of play: `WorldClock::Run` (42F200). The clock stands while the game is paused, and
  a frame longer than one second counts as one second, so a long wait for the disk costs at most one second of game
  play: `Clock_SetFrameTime` (42F250).
- A new game starts at 6:00 on map 14, the Avatar's home world: `SaveGame::ReadHeader` (51E770).
- The journal counts months of 28 days: `Journal_AppendText` (42E0C0).
- Clocks in houses work: the hands show the game time (`AnimateClockProcess::Run` (654B10)), and using a clock tells it (`Usecode_UseClock` (654D80)).
- Map scripts can set or advance the clock, but never past 23:59 of the same day, and can test if it is before or after a minute of the
  day: `Trigger_RunScript` (54F850).

Things that go by the clock: light and sky (section 2), moons (3), the storm (5), the hours of
nameless people and some schedules ([npc-schedules.md](npc-schedules.md#6-when-npcs-exist)), sounds with hours of their own (`SoundTemplate::PickRandomSound` (531D60)), and songbirds,
which are silent from 18:30 to 5:30 (`AI_Songbird::UpdateLanded` (532440)). In conversations the hour is read, but compared with wrong
numbers, so evening greetings never appear.

## 2. Day and night

- The sun gives light from 5:30 to 18:30. Moonlight is on before 7:30 and after 16:30, so both shine at dawn and dusk:
  `Weather::Update` (5B8BA0).
- Daylight for surfaces rises from 6:30 to 7:30 and falls from 16:30 to 17:30: `Weather::UpdateSkyLightLevel` (5BC6F0). The night is therefore longer than the sky suggests.
- Colour and direction of the light come from a table with ten times of day, blended in between: 0:00, 4:30, 5:30, 6:30, 7:30, 12:00,
  16:30, 17:30, 18:30, 19:30. A clear noon is nearly white (255, 255, 240), moonlight is blue (70, 70, 200): `Weather::UpdateSunlight` (5B9F90).
- Bad weather pulls the colours toward a second table: a stormy noon is grey (100, 100, 100), a stormy night has no moonlight at all. The
  full storm colours are reached at half strength of the storm: `Weather::UpdateSunlight` (5B9F90).
- Looking into the sun whitens the picture if nothing stands in the way; this is tested every 250 ms: `Weather::UpdateSunGlare` (5BBC60).
- Maps marked as indoor have neither sky nor sun, wind or weather.

**Darkness that swallows the day.** Some objects are registered as sources of darkness: `Weather::AddDarknessSource` (5BC840). Property 0x52 is the radius. Within half
of it the daylight is gone, from there to the full radius it comes back: `Weather::UpdateDarknessSources` (5BC9E0). Only the nearest source counts.

## 3. The two moons

`Weather::DrawMoons` (5BBF70) draws them from 17:30 to 6:30. They fade in and out during the first and last two hours of that time.
- Each has eight phases, and the phase is tied to the place in the sky: in one night a moon crosses half a circle and goes through four
  phases.
- The first moon begins each night one phase further than the night before, so its month is 8 days. The second jumps by four
  phases each day, so its nights simply alternate between two patterns.
- From a storm strength of 0.25 on they are hidden. Map 14 has none.
- They do nothing else. No code was found that lets moongates, tides, magic or creatures look at the phases. **[M]**

## 4. Moongates

Moongates do **not** depend on the moons or the time of day. In the circle of stones the game asks for a mantra. The
right word, for a gate that the story has opened, opens a gate that can be used after 2 s: `MoongateInputProcessor::Run`
(65BB90). It stays until somebody steps through. The Orb of the Moons, if it lies there, goes back into the inventory.

`Usecode_TouchMoongate` (6336A0) moves the traveller: always the Avatar, turned by 180 degrees at the arrival. A gate that would lead to a place less than 256
units away only closes. The table is in `MoongateTable::MoongateTable` (65B840):

| No. | Mantra | Map | Story flag |
|---|---|---|---|
| 1 | mu | 9 | 2 |
| 2 | ahm | 9 | 0x31 |
| 3 | summ | 9 | 0x75 |
| 4 | lum | 9 | 0xA4 |
| 5 | beh | 9 | 0xF9 |
| 6 | cah | 9 | 0xEC |
| 7 | om | 22 | 0xDE |
| 8 | ra | 9 | 0x7B |

A gate without a number runs the script of a marker within 384 units instead.

## 5. Weather

### One storm for the whole world

The weather is one round storm that drifts over the map. It has a centre, a radius of 25,000 units (about 195 tiles) and a strength from 0 to
1. The weather at a place is the strength of the storm there: `Weather::GetWeatherAt` (5B8890).
- In the inner fifth of the radius it is full, then it falls evenly to 0 at the edge.
- Every 45 s (300 game seconds) the storm changes its course by up to half a radian (29 degrees) and its speed by up to
  50, at most 200 (units per 5 game seconds). Its strength grows by 0.05; from 0.7 on it grows or shrinks by 0.05 with
  equal chance. When it leaves the map on one side, it comes in again on the other: `Weather::Update` (5B8BA0).
- It starts in the middle of the map with strength 0: `Weather::Reset` (5B7E00). A new storm therefore needs about 10 minutes to become strong,
  and then it stays strong. Whether you get wet depends on whether it passes over you.
- Map 61 always has a strength of 0.6: `Weather::Update` (5B8BA0).
- Scripts can send the storm to a place within a given time and change its strength; options leave out rain or lightning, hold it in
  place, make the rain acid or halve the fog: `Weather::MoveStorm` (5B8A10).

| Local strength | Stage | What you notice |
|---|---|---|
| below 0.1 | 0 | clear |
| 0.1 | 1 | clouds close in, complete at 0.35 |
| 0.25 | 2 | moons gone, fog begins to thicken |
| 0.5 | 3 | rain begins, colours are fully grey |
| 0.75 | 4 | full gusts of wind, lightning |

### Rain

Up to 256 drops fall in a square of 1024 units around the camera, at 960 units per second. Their number is 512 ×
(strength − 0.5). Each drop looks for a roof, the ground or water below and makes a splash there for half a second:
`Weather::UpdateRain` (5BCE50). "Acid" rain only looks different here; no damage was found in the weather code. **[M]**

### Lightning and thunder

- About every 0.75 s the game rolls 0 to 82. If the number is below 25 × (strength − 0.75), lightning strikes. At
  strength 1 that is every 9 s or so: `Weather::Update` (5B8BA0).
- The bolt falls up to 6,250 units from the centre of the storm in each direction, not at the Avatar. **It harms
  nobody**: it is a flash of up to a quarter second, a bolt effect without a target if you look that way, and a thunder: `Weather::StrikeLightning` (5BD440). **[M]**
- The thunder comes late, by the true speed of sound: about 21,200 units per second, which is 331 metres at 64 units
  each. During a conversation or a scene it has 30 % of its loudness: `Weather::UpdateThunder` (5BD8D0).

### Wind

The wind comes in gusts and turns slowly at random: `Weather::UpdateWind` (5BB040). A gust grows for a moment, then fades. Growth and fading go
in steps, one every 5 game seconds (0.75 s). There is a step in every frame only while the storm is being moved by a script or spell, or while the
darkness or the colour under water changes. `Weather::Update` (5B8BA0)

| Stage | Pause between gusts | Gust grows for | Growth per step (at most 255) |
|---|---|---|---|
| 0 | 3 to 11 s | 50 ms | 8 |
| 1, 2 | 8 to 16 s | 50 ms | 10 |
| 3 | 5 to 8 s | 0.25 to 0.4 s | 25 |
| 4 | 2 to 7 s | 1 to 2 s | 26 to 50 |

A gust shorter than a step still grows once. It fades by 1 per step, by 10 in stage 4. In calm weather a pause is sometimes 3 to 13 s longer. The wind only plays sounds and moves hanging things (section 9). It does not push
people, arrows or the ship. **[M]**

### Fog

Storms make the view shorter from strength 0.25 on. Fog zones placed on the map add their own colour within their radius. Under
water, in poison and in lava the camera has its own thick fog: `Weather::UpdateFog` (5B97E0).

## 6. Lights and torches

- A torch in the hand (types 0x23F and 0x360) burns 600 s, type 0x240 burns 240 s, both with a light of 400 units: `AvatarTorch::StartBurning` (419D70). What is left stays with the
  item, so putting it out saves fuel.
- Under 15 s the light gets smaller. In water that is deep enough to swim, the torch goes out at once and **all its fuel is lost**: `AvatarTorch::Run` (41A3C0).

## 7. Water

### Where water is

Each map has a base height of 1200 and gentle waves: `Map::Map` (4DF350). Invisible "Water" objects (type 0xBD6) raise or lower the surface: `ChunkGrid::ComputeChunkWater` (570480).
- A marker acts on the terrain points around it, up to four tiles away, weaker with the distance.
- With the option 0x8000 the water has exactly the height of the marker, in its whole chunk (8 × 8 tiles) or in a rectangle given by
  property 0x60.
- The link number of the marker holds the height of the waves (bits 0 to 11), the kind of liquid (13 and 14) and that option (15).
- If a script moves such a marker, the water follows: `ChunkGrid::UpdateWaterUnderObject` (52D5B0). That is how rooms are flooded or drained. **[M]**

There are **no tides**, and the waves are a fixed pattern of 64 × 64 values made at the start: `Map_InitAll` (4DF180). The surface does not rise and fall
in time.

| Kind | Liquid |
|---|---|
| 0, 3 | water; an empty bucket dropped in is filled (`Usecode_DropBucket` (5EA410)) |
| 1 | poison, brown (bluish on map 22) |
| 2 | lava, by its red fog **[M]** |

### Swimming and diving

- A person treads water where it is deeper than 101 units (times the size), else wades: `UAMovementCon::UAMovementCon` (5796E0).
- The Avatar dives when looking down by more than 40 degrees; a flatter look keeps the head up: `UAMovementCon::SetTargetPitch` (57C070).
- **Heavy gear sinks.** Under water the Avatar sinks or rises by 30 − 200 × armour / (highest armour + 10) units per second, where armour is
  that of body and shield. Without armour one floats up: `UAMovementCon::ApplyVerticalSwim` (582830).
- A person can climb out onto ledges up to 160 units high; from the ground it is 210: `UAMovementCon::ExecuteClimb` (57EF00).

### Breath

The Avatar has 100 points of breath. All in `AvatarMovementCon::Run` (418B80):

| Situation | What happens |
|---|---|
| under water | −1 every 300 ms: 30 seconds of air |
| head above water | +1 every 20 ms, but at most 1 per frame: full after 2 s at 50 frames per second or more, 3.3 s at 30 |
| no breath left | after 100 ms 1 damage **per frame**: 30 a second at 30 frames per second, 60 at 60 |
| map 14 | no loss |
| levitating with the head under water | counts as under water |

Mana Breath pays with mana instead of breath.

**The deep sea.** On Britannia (map 9) open water deeper than 800 units is deadly even at the surface. The test is made at every step
(`UAMovementCon::BeginMove` (581190)). The breath goes at (depth − 1400) / 100 times the normal speed, at least a tenth of it: five minutes of air down to a depth of 1410, 30 s at 1500,
5 s at 2000. At 0 the Avatar loses 20 points **per frame**, dead in a blink. Mana Breath does not help. This
is the invisible fence around the continent: `AvatarMovementCon::Run` (418B80).

**Poisonous water** (kind 1) adds one point of poison every 200 ms, but not on map 22, not on map 14 and not with the Swamp Boots: `AvatarMovementCon::Run` (418B80).

## 8. Falling

- Gravity is 627.2 units per second², exactly 9.8 × 64: `Physics_InitGravity` (4EF740).
- A fall begins when the ground drops by more than the step limit (150 for the Avatar, see [npc-movement.md](npc-movement.md#1-what-a-body-can-do)), and
  it begins with 160 units per second downward: `UAMovementCon::ExecuteInterrupt` (57EC70).
- **Only the Avatar is hurt**: `AvatarMovementCon::FinishMove` (419460). The damage grows evenly from 0 at 320 units per second to 30 at 3136. There is none on
  landing in water that is deep enough to tread, and none on map 14.

| Fall (units) | Metres | Damage, about |
|---|---|---|
| 200 | 3 | 2 |
| 500 | 8 | 5 |
| 1,000 | 16 | 8 |
| 2,000 | 31 | 13 |
| 7,800 and more | 122 | 30 |

  The heights are computed from the numbers above. A new Avatar has 30 health, so only a fall of more than
  about 7,800 units kills a healthy one. **[M]**
- After a hard landing the character cannot act for 1.4 s: `UAMovementCon::PlayLandingAnimation` (57FC00).

## 9. Loose, hanging and pushed things

### Loose things

A thing moves freely after a push (explosions, the Gust and Fireball spells, breaking things) or after it was dropped (`Item_FinishDrop` (44CD40)). It flies, turns and
bounces until it lies still: `PhysicsManager::ApplyImpulse` (4AADE0), `RigidBody::Update` (4ED440). Fixed
objects and types with weight byte 255 never move.
- The heavier the thing, the slower it spins; the weight includes the contents: `GameObject::ApplyImpulseWithSpin` (4BF900).
- **Floating**: the program divides weight by volume. Lighter than water floats, heavier sinks:
  `RigidBody::ComputeForces` (4ED030). The drag of the water is applied once per step of the program, not by time, so
  things stop sooner at a high frame rate.
- The motion ends at rest, or after 2 s in all of being stuck: `RigidBody::Update` (4ED440).
- **Gust** pushes items with a weight byte up to 254 within 128 units: `BlowItems::Run` (643C80).
- **Attractors** (type 0x8BA) pull or push the Avatar, creatures and items lighter than 128 (weight byte), out to 1920 units. They move things
  every second frame, so they pull harder at a high frame rate. A *higher* strength in the order makes *smaller* steps: `AttracterRepellerProcess::Init` (634470), `AttracterRepellerProcess::Run` (634520).

### Hanging things

Signs, lamps and chains swing when they are pushed or when a gust begins: `HangingItem::Run` (5E7520). Using one gives a push of 3/7, a hit a full one: `Usecode_PushHangingItem` (5E8030), `Usecode_HitHangingItem` (5E80A0). A normal sign swings up to 60 degrees with
a period of 1.8 to 2.2 s, and has half its swing after 4 to 6 s: `HangingItem_DefaultSwing` (5E8110). The numbers can be set per object in property 0x3D, those of the turning in 0x41: `HangingItem::Init` (5E72C0).

## 10. Platforms, lifts and moving things

Everything that carries a rider shares one mechanism: the riders are moved along with the carrier. Ten types of object are never carried, and a
person more than 50 units below the deck is lifted onto it: `MovingSupport_AddRider` (4EA210).

| Thing | Behaviour | Function |
|---|---|---|
| Floating platform (0x7EC) | empty: bobs 8 units and tilts a few degrees. Option 0x8000: sinks 16 units in 0.75 s under a rider. Option 0x10000: travels to the marker with the same link within 128 units. Comes back in 1 s when empty | `FloatingPlatformSupport::Update` (629A30), `FloatingPlatformSupport::OnRiderAdded` (629420), `FloatingPlatformSupport::OnRiderRemoved` (629600) |
| Lift (0x7F0) | follows a smooth track through markers with rising links, 70 units per second unless the script says otherwise | `LiftSupport::Update` (62AF30) |
| Floating lantern (0x3F7) | the same track, bobs 22 units every 4 s | `NewFloatingLanthorn::Run` (62A280) |
| Levitation (spell) | a disc under the caster rises 32 units per second, at most 2048, and stops below a ceiling; gone when nobody stands on it | `LevitationSupport::Update` (62BA60), `LevitationSupport::FindCeiling` (62B950) |
| Portcullis (0x409) | 125 units in 39 steps | `AnimatePortcullisProcess::Run` (631910) |
| Sliding portcullis (0xCD4) | 180 units to the side or up, or 240 down | `SlidingPortcullis_Open` (632270) |
| Stone block (0x8AC) | 4 units every 100 ms; when blocked it stops, goes back, waits 1.6 s or vanishes, by its order | `StoneBlockProcess::Run` (633E70) |
| Pressure plate | script 0 for the first thing on it, script 1 when the last one leaves; any object counts, not just the Avatar | `Usecode_PressurePlate` (5E6860) |

A script order for a lift packs start and stop, path mode, speed in tens, direction and a link offset into one number (property 0x3D): `LiftSupport::Update` (62AF30).

**Movers started by map scripts** (`Trigger_SendToObject` (5510A0)):

| Mover | What it does | Function |
|---|---|---|
| To an object | straight to another object in 0.5 to 15.5 s | `ItemMover::ItemMover` (54A860) |
| By steps | 4, 8, 16 or 32 units per step, 10 steps a second, along the axes. It makes one step less than ordered (a counting mistake) | `AbsItemMover::AbsItemMover` (54B1D0), `AbsItemMover::Run` (54B3C0) |
| Along markers | from marker to marker with rising links, then again from the first | `PathEggFollower::Run` (54BA10) |
| Floating | small circles and bobbing | `FloatingItem::FloatingItem` (54C440) |

At the end or at each marker they run script event 2, at an obstacle event 3.

## 11. The ship

- Its sea level is fixed at 2008, whatever the map says: `Ship::Update` (61EFE0). On maps with other water it would float in the air or under water.
- It sails 200 units per second (`Ship::HandleMessage` (6210F0)) and needs 4 s for a turn of 180 degrees (`Ship::StartTurn` (621010)).
- It always rocks: 8 units up and down, about 6 degrees one way and 3.4 the other, with periods of about 22 to 30 s.
  Storm and waves make no difference: `Ship::Update` (61EFE0). One flag makes it rock ten times as fast for 4 s,
  probably after a hit **[L]**.
- Before each step it tests for ground above sea level and stays 1024 units from the edge of the world: `Ship::IsWaterAt` (620E80). Blocked, it tries 70 degrees to each side, then
  stops. The test applies only when the Avatar steers.
- Taking or leaving the helm near a dock marker moves the ship in or out by itself in 4 s: `Ship::ToggleSailing` (61FB70), `Ship::UpdateDocking` (620B80).
- The cannon fires 3000 units ahead, once a second: `Ship::FireCannon` (6214F0).

## 12. Sleeping and resting

When the Avatar lies down in a bed the clock runs 200 times as fast: `PlayerControl::LieDown` (524D80). Eight hours pass in about 22 s.
- After 8 game hours, health and mana are full. This works only on Britannia (map 9) and only once in 24 game hours: `PlayerControl::RestInBed` (525000).
- Everything that counts game time gets the higher speed (`GameWindow::RunFrame` (49F610), `Clock_SetFrameTime` (42F250)): the clock, the weather, loose things,
  running spells, poison, and the waiting times of NPCs. Poison takes at most one point per frame (`NpcManager::UpdatePoison` (4F9920)). Walking uses
  real time (`UAMovementCon::Run` (57DEF0)). NPCs with clock times get their new orders, but nobody walks faster, and a change that lasts only one game minute can be missed ([npc-schedules.md](npc-schedules.md#3-the-schedule-file-staticactivityflx)).
- Getting up takes 1.5 s: `PlayerControl::LeaveSeatOrBed` (5248B0). The bed is not reached if the walk to it ends more than 50 units away (35 for a chair) or 16 in height: `PlayerControl::OnPathFinished` (524100).

## 13. Going to another map

`GameWindow::ChangeMap` (49ED20) does the work, called by scripts (`MapChanger::Run` (54A590)), moongates, the world map and two story scenes.
1. Six spells on the Avatar are kept: Light, Infernal Armor, Ethereal Sight, Day, Invisibility and Mana Breath (`SpellManager::SaveAvatarSpellsForMapChange` (5F1760)). All others end.
2. The Avatar is stored in the NPC table and taken off the map (`NpcObjectTable::StoreNpcFromMap` (4F2780)). Sounds, effects and unfinished journeys stop.
3. The new map is loaded and the Avatar placed at the marker. An option keeps the direction and the exact offset to the marker, so that the seam of two maps is not noticed.
4. The script of the marker runs, and open containers are closed or refreshed.

The clock does not move on. Weather belongs to all maps together; indoor maps just do not show it.

## 14. For editing

- Things counted **per frame** change with the computer: drowning damage, damage of the deep sea, attractors, braking in water. Their values were surely chosen at 20 to 30 frames per second **[L]**.
- Water needs no terrain work: place a "Water" object with option 0x8000 and property 0x60.
- Drowning can be switched off only by giving a map the number 14, which also switches off fall damage and the moons.
- A lift or platform needs a gap: it is blocked by anything solid in its way.

## 15. Open

- Whether acid rain hurts through a script of the map.
- What sets the rocking flag of the ship.
