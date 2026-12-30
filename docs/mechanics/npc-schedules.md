# NPC schedules and activities

What the people of Britannia do when nobody talks to them or fights them: where they stand, what their hands do, when
they walk to another place, and when they exist at all. How they find their way is in
[npc-movement.md](npc-movement.md); the clock is in [world.md](world.md#1-clock-and-calendar).

**How this was found.** All of it comes from reading the decompiled code of `u9.exe` and from the shipped data files. It
was not tried in the running game. Tags: **[H]** read directly at the address given, **[M]** read, but the meaning is
inferred, **[L]** a guess. A statement without a tag that names its function is [H]; counts were made in the data files
named with them. Addresses are hexadecimal. Distances are world units: 128 units are one terrain tile, 64 are meant as
one metre. Times are real time unless the text says game time (one game hour is 9 real minutes).

## 1. The short version

- Every NPC has one **default activity** ("stand", "loiter", "wander", ...) and may have named lists of
  orders, its **schedules**. 215 of the 352 NPC numbers have at least one, 617 in all.
- The file format can do a full day by the clock. The shipped game hardly uses it: only 7 schedules of 6 people contain
  a clock time (section 5). Most schedules are started by map scripts when the story moves on.
- The day and night life that a player does see in towns mostly comes from something simpler: 45 nameless people on the
  map of Britannia have **hours** in which they exist (section 6). A day-shift peasant does not go home at night; at
  night that peasant does not exist.
- People you cannot see do not act out their gestures and pauses. Only their journeys and their clock times count.

## 2. Two layers: activities and master activities

An **activity** is one simple thing: walk about, hammer, sit in a chair. It is a small process that lives until it ends
or is stopped. A **master activity** picks activities one after the other; the shopkeeper, for example, changes between
loitering and reading. Both kinds are made from one number by `ActivityManager::CreateActivity` (404D70).

| No. | What the NPC does |
|---|---|
| 1 | stand |
| 2 | loiter: short steps about the home point |
| 3 | wander without a home |
| 4 | patrol between markers |
| 5 | pace up and down |
| 13 | mixed idling of a person (master activity) |
| 16 | blacksmith (master) |
| 17 | beggar (master) |
| 18 | shopkeeper (master) |
| 20 | pray |
| 23 | listen: nods and similar gestures |
| 24 | one gesture, chosen by the parameter |
| 25, 26, 27 | touch, get, put an object |
| 28 | turn to face something |
| 29 | idling of a creature (master) |
| 30 | patrol of a ship |
| 31, 32 | sit in a chair, sleep in a bed |
| 33 | random gestures |
| 34 | drink (master) |
| 35 | patrol with pauses |
| 36 | patrol without loitering first |
| 37 | lie down for good ("dying") |
| 38 | like 13, but ends when out of sight |

Numbers the program does not know are ignored; the NPC then does nothing new. The shipped data uses some of them all
the same: 0, 15, 19, 21, 22, 39, 41, 42, 43, 45 and 60001 to 60004. Of these only 0 is common, as "nothing".

The most used numbers in the schedules are 1 (95 times), 0 (54), 13 (40), 23 and 24 (29 each), 28 (18), 18 (16), 4 (13),
20 (12) and 31 (11). As default activity, 229 of the 352 records say 0; then come 2 (24), 1 (21), 29 (19), 13 (15)
and 33 (11).

The default activity is in the NPC record at +4E, its parameter at +50. Property 0x44 of a placed NPC can replace both,
and properties 0x46 and 0x47 can hold another home point: `NpcObjectTable::InitNpc` (4F29D0),
`NpcRecord::GetHomePosition` (4F3BB0).

## 3. The schedule file (`static/activity.flx`)

Each NPC number has one record in this archive. It is read by `ActivityManager::LoadSchedules` (4033D0).

| Part | Layout |
|---|---|
| Head | u32 count of schedules, u32 size |
| Schedule | number (1 byte), name (15 bytes), then entries; the last is a full 9-byte entry whose kind is FF |
| Entry (9 bytes) | kind (1 byte), first word, second word, start minute, last word; the upper 14 bits of the last word are a time |

A schedule has room for 32 entries, the end entry included. They run in order, and after the last one the list starts again.

If an NPC has no valid current schedule, schedule number 1 runs, but only if it is the first in the record. Otherwise the NPC does its
default activity until a script starts a schedule: `ActivityManager::Update` (403CB0).

What the kinds do, all in `ActivityManager::RunSchedule` (4043D0):

| Kind | Order | In the shipped file |
|---|---|---|
| 0 | nothing | 36 |
| 1 | walk along the highway from point *first* to point *second* | 145 |
| 2 | the same, running | 11 |
| 3 | be put at once at marker *first* on map *second*; the marker must be in the point list of `highway.dat`, otherwise nothing happens | 218 |
| 4 | activity *first* with parameter *second* for *time* seconds; 0 = without end | 386 |
| 5 | use the NPC itself with trigger code *first* | 1 |
| 6 | use the nearest object of type *first* within 1280 units (512 in height) | 1 |
| 7 | start another schedule, come back later | 1 |
| 8 | go back to the schedule before | 0 |
| 9 | run script *first* on the NPC | 12 |
| 10 | change to schedule *first* | 265 |
| 11, 12 | label, go to label | 1 each |

Schedules started with kind 7 are stacked up to 8 deep. A push beyond that is silently ignored; a push of a schedule
that is already on the stack goes back to it: `ActivityManager::PushSchedule` (404C40). Map scripts use the same two doors, push and replace, from
`Trigger_RunScript` (54F850); replacing is `ActivityManager::ReplaceSchedule` (404B50).

**Clock times.** An entry with a start minute is a timed entry. Its window lasts until the next different start time in
the list, and the last one runs on to the first: `ActivitySchedule::ComputeEndTimes` (403590). When the clock leaves the window, the running activity is
stopped and the list jumps to the entry whose turn it is: `ActivityManager::FindCurrentEntry` (4042C0). Two traps for editors:
- if a schedule has only one timed entry, its window is a single game minute (9 real seconds). That is enough to change to another
  schedule, which is how the shipped data uses it, but too short for an activity. While the Avatar sleeps in a bed, a game minute
  lasts only 45 ms, less than the time between two turns of an NPC, so such a change can be missed. **[M]**
- Minute 0 (midnight) counts as minute 1.

**Two things that do not work as the data expects:**
- *Pauses made with activity 0 do not wait.* Starting the activity that already runs returns at once (`ActivityManager::StartActivity` (404AB0)), and 0 is
  what an NPC has when it does nothing. The designers' stops of 900 seconds with number 0 are therefore skipped, one
  after the other.
- *Nobody acts unseen.* If the NPC is not loaded, the activity is not started and the next entry follows (`ActivityManager::StartActivity` (404AB0)). A
  distant NPC runs through its list at once. Only journeys, jumps to a marker and clock windows hold it up.

**Who is looked at when.** `ActivityManager::Update` (403CB0) serves 16 of the 352 records per frame, so each NPC gets its turn every 22 frames:
about 0.7 s at 30 frames per second. Records with a special flag (+CB, 0x20) are served every frame. An NPC acts only
if `NpcRecord::IsFreeToAct` (4F1F10) says that it is alive and not hindered.

**Interruptions.** Combat and conversation take the place of the activity (`ActivityManager::SetCombatOverride` (4041B0), `ActivityManager::SetConversationOverride` (404240)). Afterwards the schedule
goes on.

## 4. Travel between places

A journey is an order to the highway manager, a list of 64 slots: `HighwayManager::AddMover` (4B5B30).

- **Speed.** The wanted time gives the speed, from 1 to 30; without a time it is 7.5. All 156 journeys in the shipped
  file have no time, so everybody travels at 7.5.
- **Near the Avatar** the NPC really walks from point to point, with a path search for each leg. A point counts as
  reached within 50 units. If something blocks the way, the NPC tries a side step: 1 time in 10 straight on again, else
  a point 128 to 383 units away, 20 to 54 degrees to one side, up to 30 tries: `HighwayManager::StartDetour` (4B63D0).
- **Far from the Avatar** it hops along the line, at most 512 units per hop, one hop every 28000 / speed milliseconds.
  (The program means 14000 / speed, but it counts the time of one frame only in every second frame.) At 7.5 that is
  about 137 units per second, a little faster than walking: `HighwayManager::MoveAlongHighway` (4B5E50).
- The manager works every second frame. A dead NPC is dropped, a conversation holds the NPC up: `HighwayManager::Update` (4B5D00).
- Kind 3 puts the NPC at a marker at once, also on another map, turned like the marker, and runs script event 2 of the
  marker: `HighwayManager::PlaceNpcAtNode` (4B6870). Most of these jumps go to map 9 (136) and map 51 (29).

There are two faults in the code [H]. In the far hops the shorter axis is not scaled with the longer one and gets the
wrong sign when the longer axis runs to lower coordinates, so an unseen traveller can zigzag beside the road:
`HighwayManager::MoveAlongHighway` (4B5E50). And if an NPC cannot get a slot, already has a journey, or no highway joins
the two points, the mark "is travelling" stays on it; it then stands until its clock window ends or something else
cancels the journey: `HighwayManager::AddMover` (4B5B30).

## 5. The people who live by the clock

These are all timed schedules in the shipped file (read from the data; how they play out follows from section 3).

| NPC | What the data says |
|---|---|
| Peiter (226) | Rounds through the town from 06:00 to 18:00, then home; back out at 06:00. The only complete day and night. |
| FarmerBob (49) | Works with the pitchfork until 19:00, walks home, sleeps two real hours (13.3 game hours), walks back. |
| Dermot (166) | Walks between stops of 5 seconds until 18:00, then goes to the tavern and drinks. The data has no way back. |
| Killigan (216) | Schedule 3 changes to 2 at 20:00. Only a script starts schedule 3. |
| Nicodemus (259) | Changes at 18:00, but the "night" is built from activity 0 and does not wait. |
| Jonah (335) | One schedule jumps to map 51, and back to map 9 at 06:00. |

## 6. When NPCs exist

**Named people** keep one record for the whole game: place, map, health, schedule. They exist on one map at a time.

**Nameless people and creatures** are copies. 109 of the 352 records are templates. When a part of the map is loaded,
each placed copy gets a free slot out of 159, with fresh values, and gives it back when the area is unloaded; its health is
stored with the object: `NpcObjectTable::InitNpc` (4F29D0), `NpcObjectTable::ReleaseNpc` (4F3030).

**Hours.** A placed copy can carry property 0x56: a first and a last minute of the day. If the clock is outside
them, the copy is not created: `ObjectStore::CreateInstance` (4CBD80). The span may cross midnight. The test is made only when the area is loaded. So
nobody vanishes before your eyes, and a night watchman appears only if you leave and come back.

45 copies on Britannia use this (found in `runtime/nonfixed.9`):

| Who | Hours |
|---|---|
| Peasants, men and women | mostly day shifts, from 05:30-07:00 to 15:00-20:00; some half days such as 06:00-10:00, 10:00-13:20, 13:20-17:00 |
| Two peasants | nights: 19:00-05:00 and 18:40-04:00 |
| Children | 07:00-19:20, 08:00-14:00, 08:30-15:00 and similar; one from 20:00 to 05:00 |
| Trinsic townsmen | 07:00-19:00, twice 06:00-18:00 |
| Pirates of Buccaneer's Den | 05:00-16:40, 06:00-17:40, 06:30-20:00; one 18:20-03:20 |
| Two bandits | 20:00-05:00 |
| Three skeletons | 18:00-06:00 |

**Seated and lying from the start.** An NPC with bit 0x100 (record +48) is put on the nearest free chair within 512
units when it is loaded, one with bit 0x40 (record +C4) in the nearest free bed:
`NPCMovementController::SitOnNearestChair` (4F4F60), `NPCMovementController::LieOnNearestBed` (4F5180). If there is
none, it stays where it is.

**Greetings by the hour are broken.** Peasants, guards, world travellers, James and a townswoman of Trinsic have separate
words for the evening. Their code asks if the hour is 1700 or more (1800 for James), but `ConversationProcess::GetGameHour` (61AF90) gives 0 to 23. The
evening words are therefore never spoken: for example `GenericPeasantMaleConversationProcess::Run` (68AD00), `GenericGuardConversationProcess::Run` (68C2D0), `JamesConversationProcess::Run` (69E420). The travellers even ask for "after 1700 and before
600" at once, which no number can fulfil: `WorldTravelerGenericMaleConversationProcess::Run` (66E4D0).

No shop hours were found. Shopkeepers have no timed schedule and no hours. **[M]**

## 7. Reactions to the Avatar

- **Near and far.** 123 records have two distances. When the Avatar comes nearer than the first, after having been
  beyond the second, the NPC is used once with trigger code 2; when the Avatar leaves beyond the second, with code 3.
  Same map only, and not while the player has no control: `ActivityManager::CheckAvatarProximity` (403840). What happens is up to the script of the NPC. Usual
  values are 250 to 400 and 50 more; Raven has 1000 and 1500, Captain Bill 800 and 1500, Leon and Bailey 80 and 100.
- **Turning the head.** Every 3 s an NPC may look at something. The chance is one eighth per visible NPC,
  plus one eighth. Half of the looks go to the Avatar for 2 to 12 s, the others to another NPC in clear view. In combat
  it looks at the Avatar for 1 to 3 s: `ActivityManager::StartRandomHeadTurn` (403FA0). A head turns at most 90 degrees to the side and 30 up or down: `HeadTurn_LookAtPoint` (4AF2F0).
- **Freezing off screen.** An activity stands still while its NPC is off screen and within 500 units of the
  Avatar, or more than 500 units above or below: `ActivityBase::Run` (4021F0). Camera scenes are the exception. An activity that is told to
  stop has 20 s to finish, for example to get up from a chair.
- **Muttering.** While idling some NPCs make sounds. This needs bit 0x100 in the record; the chance rises
  the longer they were silent: `Npc_PlayLoiterSound` (410630).

## 8. What the activities do in detail

### Moving about

| Activity | Behaviour | Function |
|---|---|---|
| Wander | turns 90 to 134 degrees left or right (150 to 209 when blocked), then walks 128 to 383 units | `ActivityWander::PickDestination` (407680) |
| Loiter | turns 20 to 54 degrees, stays within 320 units of home, waits 1 to 5 s; on screen it turns to the Avatar in 30 % of cases | `ActivityLoiter::Perform` (408380), `ActivityLoiter::PickDestination` (4084C0) |
| Patrol | walks to the marker (type 0x46E) whose link is the parameter, then link + 1 and so on, each within 1280 units; at each one script event 2 of the marker runs; after the last comes the first | `ActivityPatrol::Perform` (407AA0) |
| Ship patrol | the same, with 2560 units | `ActivityShipPatrol::Perform` (40A430) |
| Patrol with pauses | rests 4 to 10 s at markers with flag 0x4000, with a gesture in 2 of 3 cases; turns back when blocked | `ActivityPausingPatrol::Perform` (40C170) |
| Pace | walks in the direction of the parameter (degrees), turns round when blocked | `ActivityPace::Perform` (408160) |
| Lean on a wall | needs a marker of type 0x1394 within 320 units; 5 tries, 3 to 6 s apart | `ActivityLeanOnWall::Perform` (405650) |

A blocked patrol makes a side step like a traveller. The detour point may lie at most 1.2 times as far from the goal as
the NPC is now (measured on the longer axis), or 512 units if that is more: `ActivityPatrol::DetourWhenBlocked`
(407D00).

### Work

- **Blacksmith** (`MasterActivityBlacksmith::StartActivity` (40D980)): 5 to 15 s of loitering, then 10 to 30 s at the anvil. The anvil (type 0x25D) must be within
  1408 units. Hammer and workpiece are made if they are missing; 15 % of the blows are followed by a rest of 2 to 5 s:
  `ActivityHammerAtAnvil::ActivityHammerAtAnvil` (405DF0), `ActivityHammerAtAnvil::OnAnimEnd` (406330).
- **Shopkeeper** (`MasterActivityShopKeeper::StartActivity` (40E210)): 5 to 15 s of loitering, then 30 to 60 s of reading. For reading a book must lie within 320 units.
  The book on the table is hidden and another one appears in the hand: `ActivityReadBook::Perform` (4088A0), `ActivityReadBook::OnAnimEvent` (408BC0).
- **Beggar** (`MasterActivityBeggar::StartActivity` (40D2A0)): looks every 3 to 6 s for the nearest being closer than 640 units and begs from it for 30 to 60 s. Any
  NPC will do, not just the Avatar. The last victim is spared for 10 to 30 s. In between the beggar loiters, makes gestures or leans on a wall:
  `MasterActivityBeggar::UpdateRunning` (40D100). Begging starts at 256 units, the first time with trigger code 99, and ends after 6 to 15 gestures. If the
  victim is farther than 256 units or out of a cone of 30 degrees to each side, the beggar walks after it, and gives up after 15 such tries:
  `ActivityBeg::ActivityBeg` (406F10), `ActivityBeg::Perform` (407040), `ActivityBeg::OnAnimEnd` (4072A0).

### Mixed idling of a person (13 and 38)

`MasterActivityHumanoidLoiter::StartActivity` (40DBC0) picks one of these; a bed is turned into loitering in 70 % of cases.

| Choice | Seconds |
|---|---|
| loiter | 5 to 20 |
| gestures | 3 to 15 |
| lean on a wall | 10 to 30 |
| sit in a chair | 7 to 20 |
| lie in a bed | 60 to 119 |
| walk to a marker of type 0x159B | 5 to 20, then gestures |

Every 10 to 20 s the NPC also looks at such a marker for 8 to 11 s: `MasterActivityHumanoidLoiter::UpdateRunning` (40DEC0). Designers can use it as a "point of interest".

### Sitting and sleeping

The NPC picks a random free piece of furniture within 320 units and 100 in height; with bit 0 of the activity parameter
set it chooses among the nearest of each type (`Object_FindRandomOfTypes` (40FED0)). It reserves the piece, so that no
two share a chair: `ActivitySitInChair::ActivitySitInChair` (40A840), `ActivitySleepInBed::ActivitySleepInBed` (40B150).
If the way is blocked it tries again up to 5 times, 3 to 6 s apart. Getting up takes 1.5 s:
`ActivitySitInChair::WindDown` (40AE20), `ActivitySleepInBed::WindDown` (40B8B0). Sleeping bags count as beds and have
their own animations. "Dying" (37) is the bed activity with a mark that lets nobody get up again.

There is no nightly bedtime for all. An NPC sleeps when a schedule, its default activity or the mixed idling says so.

### Hands and gestures

- **Random gestures** (`ActivityRandomGestures::PickGesture` (405A10)): one of seven, at 50 to 89 % of full speed, with pauses of 1 to 4 s. If something is in the
  hand, gestures with both hands are left out.
- **Listening** (`ActivityListener::PickGesture` (406650)) picks from eight, **praying** (`ActivityPray::PickPrayer` (406B40)) from three.
- **One gesture** (`ActivityGesture::ActivityGesture` (409130)): bits 0 to 11 of the parameter are the number in a table, bits 12 to 14 make it slower by 10 % each,
  bit 15 repeats it. If the gesture needs a tool, the tool is made in the hand: this is where FarmerBob's pitchfork comes from.
  It is not taken away afterwards: `ActivityGesture::Terminate` (4093D0).
- **Touch, get, put** (`ActivityTouchGetPut::ActivityTouchGetPut` (409880)): bits 0 to 12 of the parameter are the link of the object, within 1408 units and 1000 in height.
  "Put" lays the thing down at a marker with that link: `ActivityTouchGetPut::OnAnimEvent` (409AE0). The height of the object chooses among
  animations from the floor to above the head: `Anim_SelectByHeight` (410090).
- **Drinking** (`MasterActivityDrink::StartActivity` (40F230)): 3 to 20 s of drinking, then 2 to 7 s of gestures,
  forever. The vessel is made if the hand is empty: `ActivityDrink::ActivityDrink` (40BC70).
- **Turn to face** (`ActivityTurnToFace::Perform` (409E50)) ends when the direction is right within 30 degrees.

## 9. For editing

- To make a figure of the day or of the night, put property 0x56 on a placed template NPC: low 16 bits first minute, high
  16 bits last minute. It needs no script. Named people ignore it.
- For a daily round use at least two timed entries, and use activity 1 (stand), not 0, for pauses.
- A schedule that never waits runs through in a few seconds and starts again. Give the last entry an endless activity
  or a clock time.
- A jump (kind 3) works only to a marker that is in the point list of `highway.dat`.
- New journeys need a highway between the two points: see [npc-movement.md](npc-movement.md#3-long-trips-the-highway-network).

## 10. Open

- The unknown activity numbers 15, 19, 21, 22, 39, 41 to 43, 45 and 60001 to 60004: planned or removed activities, but no text names them.
- What the default activity 0 looks like: which idle animation plays was not followed.
- Which map scripts start which schedule: that needs a pass through `static/triggers.flx`.
