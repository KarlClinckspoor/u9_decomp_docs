# How the Avatar, NPCs and creatures move and find their way

What a body can do (step, climb, jump, swim), how fast it is, and how it finds its way. What makes an NPC set off is in
[npc-schedules.md](npc-schedules.md); water, breath and falling are in [world.md](world.md).

**How this was found.** All of it comes from reading the decompiled code of `u9.exe`, and the layout of `highway.dat`
was checked against the whole shipped file. It was not tried in the running game. Tags: **[H]** read directly at the
address given, **[M]** read, but the meaning is inferred, **[L]** a guess. A statement without a tag that names its
function is [H]. Addresses are hexadecimal. Distances are world units: 128 units are one terrain tile, 64 are meant as
one metre.

Ultima IX has no navigation mesh and no walk grid made in advance. A creature searches its way on the spot, against the real geometry
of the level. Long trips follow a road network of placed markers.

## 1. What a body can do

Everybody has a **movement controller**, the part of the program that carries out steps, turns, climbs and jumps. A common base sets the limits, and each kind
of creature changes some: `UAMovementCon::UAMovementCon` (5796E0). All limits grow with the size factor of the body.

| | Base | Avatar | People | Other changes |
|---|---|---|---|---|
| step up | 50 | 50 | 50 | goblin 42, wolf 20, giant rat 20, spider 150 |
| step down without falling | 100 | 150 | 50 | goblin, brute and skeleton 150, peasants 32, spider 250, flyers 0 |
| steepest ground | 40° | 40° | 40° | giant rat and Crusty 30° |
| climb | up to 210, out of water 160 | same | same | small rat 5 |
| jump far / high | 250 / 100 | 450 / 200 | 250 / 100 | |
| turning per second | 180° | 180° | 180° | giant rat 1000°, songbird 720°, small rat 360°, dragon, ship and spider 90°, swan 45° |

Sources: Avatar `AvatarMovementCon::AvatarMovementCon` (418770); people `NPCMovementController::NPCMovementController` (4F4CA0) and `HumanoidMoveCon::HumanoidMoveCon` (4BB7C0); goblin `GoblinMovementController::GoblinMovementController` (4AC700); wolf `WolfMovementController::WolfMovementController` (5C0450); giant rat `GiantRatMovementController::GiantRatMovementController` (4A8260); spider `SpiderMovementController::SpiderMovementController` (53E960); small rat `SmallRatMovementController::SmallRatMovementController` (52EC10); Crusty `CrustyMovementController::CrustyMovementController` (4436E0);
dragon `DragonMovementController::DragonMovementController` (4524E0); swan `SwanMovementController::SwanMovementController` (53FC50); ship `ShipMovementController::ShipMovementController` (523B80). "Avatar" is what the player controls. The Legs of Sentri raise the jump to 675 far and 250
high: `Avatar_EquipArmor` (413A50).

**Steps.** A blocked step is tried straight ahead, then 15 degrees to each side, then again with shorter
steps, so a body glides along walls by
itself: `UAMovementCon::ExecuteStep` (57FD10), `UAMovementCon::CanMoveTo` (580280). People and the Avatar try four lengths, each half of the one before; all others three, each a third of the one before.

**Slopes.** On ground steeper than the limit a body slides at 400 units per second: `UAMovementCon::UpdatePosition` (582090). While it slides, a drop may be
five times as deep as usual before it counts as a fall: `UAMovementCon::CheckTravelTypeChange` (5805A0).

**Climbing.** The ledge is looked for 30, 15 and 7.5 units in front. It must be higher than a normal step and need no more than the
limit, and there must be room for the body above. It works from walking, running, treading water and jumping: `UAMovementCon::ExecuteClimb` (57EF00).

**Jumping** works only from walking or running, and the goal is moved up if it lies more than the "step down" limit lower (100 units; Avatar 150, people 50). The program tests the path in two straight halves with the middle 35 units
higher; if the body would touch something, the jump ends at the last free point. Only if the very first piece is blocked there is no jump: `UAMovementCon::ExecuteJump` (57F310). Levitation Boots turn the jump key into a
switch for hovering, on maps 40 and 58 only: `AvatarMovementCon::ExecuteJump` (4193A0), `AvatarMovementCon::SetFlyCheat` (419420).

**Turning first.** If the goal of a turn-and-go order is more than 90 degrees off, the body turns until it is 81 degrees off, and
only then starts to walk: `UAMovementCon::TurnIfBehind` (57C530).

**Stuck bodies.** A body put near a point is tried at the point, then in five square rings around it, and at last by
force: `UAMovementCon::TeleportNear` (57D330). An NPC that is stuck goes back to its home point (properties 0x46 and
0x47, else the place in its record) if that is nearer than 1000 units, otherwise to a free place nearby. For the Avatar
it is always a free place nearby: `UAMovementCon::FixUpPosition` (5809C0).

The ground under a standing body is checked only every 500 ms, under a swimming one every 200 ms (the Avatar: every frame): `UAMovementCon::SetTravelType` (57D740).

## 2. How fast they are

Speed is not a number of the character. Each walking animation has a stride length and a stride time, and the size factor
multiplies the result: `UAMovementCon::SetStrideForAnimation` (582CA0).

| Animation | Stride | Seconds | Units per second | Used for |
|---|---|---|---|---|
| 0xAE | 126 | 1.033 | 122 | walking |
| 0xBC | 116 | 1.2 | 97 | walking, NPCs |
| 0x2C1 | 62.1 | 1.167 | 53 | walking, NPCs with record +24 equal to 1 (women **[M]**) |
| 0xAD | 201 | 0.733 | 274 | running |
| 0xAF, 0xB0 | 131.2 | 0.367 | 358 | running sideways |
| 0xB3, 0xB4, 0xB5 | 57.6 | 0.5 | 115 | walking back and sideways, running back |
| 0xC1 | 57.6 | 0.5 | 115 | swimming forward |
| 0xBD | 44.8 | 0.5 | 90 | swimming back |
| 0xC2, 0xC3 | 25.6 | 0.5 | 51 | swimming sideways |
| 0xB8 | 150 | 0.6 | 250 | |
| 0xBA | 115 | 1.0 | 115 | |
| 0xB9 | 39.45 | 0.6 | 66 | |
| 0xBB | 2507.52 | 0.967 | 2593 | probably a typing error in the program **[L]** |
| none of these | 64 | 0.2 | 320 | creatures without a stride of their own; flying takes a quarter of the time |

So running sideways is faster than running straight ahead (358 against 274). **[H]** for the numbers; it was not tried in the game.

An option can multiply the speed of the Avatar; one key command switches it: `UAMovementCon::UpdateStrideSpeed` (583450), `Avatar_ToggleSpeedFactor` (584720).

## 3. Long trips: the highway network

Schedules (going home, to work, to the tavern) send people along **highways**: chains of points that the designers placed as
markers. The file is `static/highway.dat`. How a journey runs, its speed and its faults are in [npc-schedules.md](npc-schedules.md#4-travel-between-places). In short:
`HighwayManager::AddMover` (4B5B30) has 64 slots, near travellers really walk each leg with the search of section 4, far ones hop along the line (`HighwayManager::MoveAlongHighway` (4B5E50)).

**The points are placed markers.** Each highway point is a marker (type 1134) whose link number is the point's id: 50000 to 64117. The file repeats
its position. For example, point 53501 is at (42449, 32328), exactly where Britannia's marker with link 53501 stands.

**The file**, little-endian:

| Part | Layout |
|---|---|
| Header | u32 point count (815), u32 highway count (149) |
| Points | point count × 12 bytes: u32 id (a marker's link), u32 x, u32 y |
| Highways | u32 byte size (2,612), then highway count records of u16 words: from-point, to-point, point count, cost, 0, then the point ids in order (the first is from, the last to) |

- The cost is the length of the path divided by 16. For example, highway 53508 → 53501 has 8 points, is 1,318 units
  long and costs 82.
- 311 of the 815 points lie on a highway. The others can still be the target of a schedule's jump (kind 3), which looks its marker up in this list: `HighwayManager::PlaceNpcAtNode` (4B6870).
- A schedule that asks for two points without a highway between them only gets an error message, and the NPC then stands still as if it were travelling (see [npc-schedules.md](npc-schedules.md#4-travel-between-places)).

## 4. One move: a small search on the spot

When an NPC or a creature sets off (to a target, a chair, the next marker), it gets a pathfinder: `Pathfinder_Create` (4B4BA0), `NewPathfinder::NewPathfinder` (501D50). The Avatar uses the same one when a chair, a bed or a
story scene moves the figure, and never has more than one at a time.

What happens, step by step (`NewPathfinder::Run` (5030E0)):
1. A small grid is laid along the straight line to the goal. **The body starts at once, straight ahead.** It does not wait for the
   search.
2. While it walks, one cell per frame is examined in the background. If this search ends before the body is blocked, the body changes to the path found straight away.
3. If it meets an obstacle (`NewPathfinder::OnMoveObstructed` (501A40)), the search is finished with a larger budget per frame, and the body
   follows the path found, from the point nearest to it.
4. If it is blocked again before the second point of the path, it gives up. What then happens is up to the caller: a side step, another try, or
   standing still.
5. If no way leads to the goal, only some callers ask for the nearest place that can be reached; the others give up.

A body that **follows** another one starts without a grid. It walks straight toward it and relies on the sideways gliding of section 1. Only when it is blocked does it lay a grid, to the place where the target stood when the walk began, and search it one cell per frame. That may be why followers get caught behind corners. **[L]**

**The grid** (`PathGrid::PathGrid` (503F70)):
- a cell is the radius of the body × √2, at most 64 units;
- at least 10 cells along the line, at most 15 across it; start and goal lie a quarter of the length from the ends.

So a detour can be about 7 cells to each side, some 450 units at most. A longer wall cannot be walked round without markers.

**The search** (`PathGrid::Search` (5044F0)) is A*, the usual method that tries the most promising cells first. A move to one of the four neighbours costs 1; the
estimate is the number of cells to the goal. The list of candidates is not kept strictly in order, so the path is good but not always the shortest. `PathGrid::TraceBack` (504390)
turns the result into a list of points, `PathGrid::GetNextWaypoint` (504840) hands them out.

**What blocks a cell is the level itself.** The game puts the creature's own collision body into the cell, asks how high the ground is, and takes the body
back. A cell is open when
- the step up or down from the cell before is no higher than the creature's *step up* limit;
- the ground is no steeper than its slope limit.

The code has a second, larger-looking limit for gentle slopes, but both values are the same number, so it has no effect. The cell of the goal
is not tested. Bodies with the flag 0x80000 treat every cell as open.

Terrain and placed pieces block alike, so **new levels need no navigation data**: NPCs walk round new walls as they do round the original ones. The
state of the search is kept in saved games.

## 5. Scripted routes and patrols

- **Script command 0x39** moves an object from marker to marker (type 1134): the one with the given link, then link + 1, link + 2 and so on. After
  the last it begins again. It moves in straight lines, without a search, and stops at an obstacle: `PathEggFollower::Run` (54BA10).
- **Patrols** walk between markers with rising links, at most 1280 units apart, and use the search. At each marker its script event 2 runs. See
  [npc-schedules.md](npc-schedules.md#moving-about).

## 6. For editing

- **Walls, rooms and other geometry** need nothing more: the search reads the level as it is. Keep steps for people at 50 units or less, and
  remember that they fall where the ground drops by more than 50.
- **Doorways** should be wider than one cell (up to 64 units).
- **Long walls** between two places need a marker or highway point at the gap.
- **New routes** for scripts and patrols are markers with consecutive links.
- **New highways** need entries in `highway.dat` for markers whose links are the ids of the new points, with the cost recomputed from the length.

## 7. Open

- What the strides 0xB8, 0xB9 and 0xBA belong to was not followed.
- Which callers of the pathfinder ask for the nearest reachable place was not listed.
