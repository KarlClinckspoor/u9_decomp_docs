# How the engine of Ultima IX works

This document describes the program behind Ultima IX: Ascension (1999): how it starts, what it does in each frame, how the world is stored and drawn, and which files feed it. The rules of the game (damage, spells, creatures) are in [mechanics](mechanics/README.md). Things that are in the program but not used are in [UNUSED.md](UNUSED.md).

**How far to trust this.** Everything was read in the decompiled program and in the shipped data files. Little was tried in the running game. The statements come from one complete reading of the code; about 85 of them were checked a second time, 7 of those were wrong and have been corrected. A statement without a mark was read directly at the address given [H]. **[M]** means: read, but the meaning is inferred. **[L]** means: a guess. Most names of classes and functions are ours, chosen from what the code does; some come from texts inside the program.

**Addresses** are hexadecimal, as the program sees them in memory: `Game_Main` (553960). They belong to version 1.19. **Times** are in milliseconds of real time unless stated otherwise.

## Contents

1. [The program in one page](#1-the-program-in-one-page)
2. [Start](#2-start)
3. [The main loop](#3-the-main-loop)
4. [Processes](#4-processes)
5. [The world: maps, objects, chunks](#5-the-world-maps-objects-chunks)
6. [Data files](#6-data-files)
7. [Saved games](#7-saved-games)
8. [Behavior of items: usecode](#8-behavior-of-items-usecode)
9. [Trigger scripts](#9-trigger-scripts)
10. [NPCs: brains, legs and daily life](#10-npcs-brains-legs-and-daily-life)
11. [Animation and models](#11-animation-and-models)
12. [Collision and physics](#12-collision-and-physics)
13. [Drawing a frame](#13-drawing-a-frame)
14. [The renderers](#14-the-renderers)
15. [Light, fog, sky and weather](#15-light-fog-sky-and-weather)
16. [Particle effects](#16-particle-effects)
17. [Windows, books and text](#17-windows-books-and-text)
18. [Conversations and speech](#18-conversations-and-speech)
19. [Sound, music and movies](#19-sound-music-and-movies)
20. [Input and key commands](#20-input-and-key-commands)
21. [options.ini](#21-optionsini)
22. [Debug screens](#22-debug-screens)

## 1. The program in one page

Ultima IX is one Windows program of about 4.6 MB, written in C++. Its working name was Ankh: a second copy says that "an instance of Ankh is already running" (`WinMain`, 4DEEC0). The game is built on the developers' own window library, OFC, which is similar in idea to Microsoft's MFC.

Six ideas explain most of the engine:

- **Everything that lasts is a process.** A door that turns, a spell, a line of speech, the walk of an NPC: each is a small object that gets a turn in every frame.
- **Everything can be saved at any moment.** Processes never save memory addresses, only numbers. This rule shaped the whole code.
- **Items are programmed in C++.** Ultima VII and VIII had a script language called usecode. Here the name survived, but it is a table of C++ functions.
- **Maps have a small script language of their own**, the trigger scripts, made by the level designers.
- **The processor does the 3D work.** Movement, light and projection are computed by the program. The graphics card only fills triangles.
- **Loading happens in the background.** Models and ground come in piece by piece while you walk.

| Part | Class or global | Address |
|---|---|---|
| Main window, owner of camera and map | `GameWindow` | object at 850228 |
| Process table | scheduler | 132E780 |
| Object maps | `ObjectStore` | loaded by 4D1040 |
| NPC brains | `NpcManager` | object at 98F324 |
| Sound | `SoundManager` | object at AD1324 |
| Camera and list of models | `Camera` | 561D90 draws a frame |
| Key commands | `KeyCommandList` | object at 84F80C |

## 2. Start

`WinMain` (4DEEC0) allows only one copy. It also looks at the name of its own file: if it does not contain "U9", another start function is called, which is empty, and the program ends without a word. Perhaps other programs, such as the editor, were built from the same source [L]. With the option TrapErrors (on by default) the whole game runs inside an error handler. A crash then shows a box with version, map and position (`Debug_ShowCrashMessage`, 556490).

`Game_Init` (553B80) then builds the parts in a fixed order:

1. two loader threads: one for raw meshes (4E39F0), one for complete appearances (4E4160),
2. the window classes,
3. about 20 managers: types, texts, pictures, areas, NPCs, spells, sounds and others (`GameResources::Init`, 496300), each with its own error text,
4. the map system (`Map_InitAll`, 4DF180) with room for 256 maps. It loads map 0 first. Map 0 is not a place: it holds the template of every NPC.

The window itself and the renderer come later: `Game_Start` makes them through `GameWindow::Init` (49D890).

At the start it also deletes the files `nonfixed.0` to `nonfixed.255` in the folder of saved games. They hold the changed state of the maps while you play, and belong to the last session.

`Game_Start` (553E70) decides what to play, in this order:

1. If the option Game/Start names a file, that file describes a ready-made character: place, attributes, items, story flags. This was made for testers and still works (`CharacterFile_Load`, 554160). See [UNUSED.md](UNUSED.md#character-files).
2. If `start.dat` exists, the last slot is loaded.
3. Otherwise the intro movie runs and a new game begins.

## 3. The main loop

`Game_Main` (553960) repeats these steps until the game ends:

1. Handle the messages of Windows.
2. **If a window has taken the full screen** (book, world map, movie; `Gump::TakeFullScreen`, 5C43E0): update and draw only that window. No process runs and the world stands still. This is why reading a book pauses the game.
3. **Otherwise**: give all processes a turn (`ProcessTable_RunAll`, 5DD540), then update and draw the world (`Game_UpdateWorld`, 497780).
4. Start a waiting movie (`Movie_StartPending`, 585540).
5. Take one random number and throw it away. So the random sequence depends on the number of frames.

There is no fixed frame rate. A process called `GameTick` (`GameTick::Run`, 49CEF0) measures how long the last frame took and passes the time on. In the same turn the physics moves, the map loader works, the windows are drawn into their pictures, and the areas around the Avatar are checked (`GameWindow::RunFrame`, 49F610). Many bugs of the game at high frame rates come from code that counts frames, or that cuts a small time to a whole number.

`Game_UpdateWorld` works through a fixed list:

| Order | Work |
|---|---|
| 1 | loader threads get their orders for this frame |
| 2 | travelers on highways, daily plans (`ActivityManager::Update`, 403CB0) |
| 3 | text windows that belong to objects |
| 4 | brains of the NPCs, then afterimages (`NpcManager::Update`, 4F72F0) |
| 5 | control of the Avatar (5B0E10) |
| 6 | sound (`SoundManager::Update`, 5351B0) |
| 7 | ships and lifts (4EA990), flashes on things that come into sight (4B6F70) |
| 8 | a waiting load or save |
| 9 | view behind the Avatar and the chunks it needs (`AvatarView_Update`, 434390), weather (5B8BA0), lights (4D7850) |
| 10 | the picture (`GameWindow::DrawFrame`, 4A09F0) |

### Clocks

`Clock_SetFrameTime` (42F250) makes several times out of one: real time, time limited to one second per frame, and game time. Game time is 0 while Time Stop runs. Most processes use game time.

The world clock counts 9000 units per game minute. One unit is one millisecond, so a game minute lasts 9 seconds, an hour 9 minutes, and a day of 12,960,000 units 3.6 hours.

## 4. Processes

A process is an object with a Run function. The base classes are `ProcessBase` and `Process`. All live in one table of 5000 places; the place is the number of the process. A second list keeps the running order.

One pass of the scheduler (`ProcessTable_RunAll`, 5DD540):

1. For each process, ask: has it ended? Is it asleep? Is it suspended? Does its mask fit the present state of the game? Do its two "ready" functions agree? Only then call Run.
2. In a second loop, delete the ended ones and wake those that waited for them.

A few details matter to anyone who wants to change the game:

- Sleep counts passes, not milliseconds. The faster the machine, the shorter the sleep.
- A process started during a pass is added at the end and runs in the same pass.
- With the 5000 places full, a new process gets no number and never runs. No error is reported (5DD6B0).
- `Process` can hold up to ten world objects. If one of them disappears, the process ends by itself (`Process::CheckObjects`, 585960). So an effect goes away with the thing it belongs to.
- Processes can wait for each other in chains. A talk is such a chain: one process for each line.
- The spell Time Stop is very simple here. It sets the mask to a value (0x40) that nearly all processes lack. Only the spell, the Avatar's own movement and animation, the frame timer, the clock process, the open book and a few others go on.

### Callbacks with numbers

When an animation ends, other code may have to react. Most programs store the address of the function to call. Here it is an index into a table of 37 functions at 78F640. An index can be written into a saved game and is still right after loading. The same trick covers the end of a walk, a blocked path, the end of a spell and a footstep.

### Type numbers

Each kind of process has a type number for the saved game, for example 0x68 for the particle system and 0x62 for the animation controller. Nearly every class has two constructors: one for the game, and an empty one for the loader.

## 5. The world: maps, objects, chunks

### Units

| Thing | Size |
|---|---|
| tile (cell of the ground) | 128 units |
| chunk (piece that is loaded and drawn) | 8 x 8 tiles, 1024 units |
| page (piece of an object file) | 4 x 4 chunks, 4096 units |
| Britannia (map 9) | 1024 x 1024 tiles, 131,072 units |

Britannia wraps around: walk off one side and you return on the other. x and y lie flat, z is up.

### Ground

A cell of `terrain.N` takes 4 bytes. It holds the height (12 bits, times 4), the direction in which the square is divided into two triangles, a "hole" bit for entrances under the ground, the texture and its rotation. Cells are kept in blocks of 16 x 16, and equal blocks are stored once.

The drawn ground has four levels of detail. The full grid is used up to 3072 units from the camera; beyond 3072, 5120 and 6144 units it gets coarser (`ActiveChunk::ComputeDetailLevel`, 52BEF0). Each step halves the grid. Where two levels meet, the finer edge is bent to the coarser one, so no gap shows (52A1F0). Collision always uses the finest ground.

### Objects

Each map has a store with two pools (`ObjectStore`):

| Pool | Record | Content | File |
|---|---|---|---|
| fixed | 24 bytes | things that never change: walls, trees | `static\fixed.N` |
| nonfixed | 32 bytes | all else: items, doors, people | `runtime\nonfixed.N`, copied to `savegame` when changed |

A page of 4 KB has room for 166 fixed or 125 nonfixed records and starts with 16 lists, one for each chunk. All links inside are offsets, so a file can be read into memory as it is. Each pool may grow to 12 MB.

An object has only a few fields: type, place, rotation, flags and, in the nonfixed pool, a link number. For an item in an inventory the link number serves as its "quality". Everything rarer is a **property**: a number from 0 to 254 with a 32-bit value. Up to three share a block of 16 bytes; a few fill a block of their own with 12 bytes. Script, opacity and the settings of the level designers are properties. A property equal to its default is not stored.

To move, an object is taken out of its list into "limbo" and set down again. If it crosses the edge of a page, its record gets a new address. So code that must remember an object keeps a **handle** instead: an entry in a table that is corrected on every move and counts its users (`ObjectHandle`, 408870).

Inventories of people live in a second store that belongs to no map.

### From record to thing

An object becomes visible in steps: it gets a slot in memory, then a model and a collision body, then a place in the drawing list. `ChunkGrid::Update` (572D60) does this for whole chunks. Loading follows the camera: chunks inside its outline on the ground, enlarged by one chunk, are wanted; the others are dropped (570A50, 5728E0). At most one finished chunk is taken over per frame, the nearest first. That avoids stutter, and explains why things pop in one after the other. The number of new meshes and appearances per frame is limited too (options MaxMeshesPerFrame 2, MaxInstancesPerFrame 5).

Indoors there is a second system. `spaces.flx` describes 239 rooms as convex bodies with walls and openings, called portals. When the camera is in a closed room, a thing outside is only drawn if it can be seen through a portal (`SpaceManager::UpdateVisibility`, 53BF50). A closed door closes its portal (53D740).

## 6. Data files

### The FLX archive

Most data is in FLX files, a format of numbered records inherited from the older Ultimas. The header was checked in all shipped archives:

| Offset | Size | Content |
|---|---|---|
| 0x00 | 0x4C | title, blanks in all shipped files |
| 0x50 | 4 | number of records |
| 0x54 | 4 | version, always 2 |
| 0x58 | 4 | size of the file |
| 0x5C | 4 | end of the data |
| 0x60 | 4 | checksum, always 0 |
| 0x64 | 4 | a free number, always 0 |
| 0x68 | 4 | alignment, always 1 |
| 0x80 | 8 per record | index: offset and size, 0 and 0 for an empty record |

The class `FlxFile` (5DEC20 to 5DFE10) can also write, grow and move records. When it opens a file it does not test version, count or checksum. A damaged archive is accepted and causes trouble later (5DEF00).

### The archives

| File | Records used | Content |
|---|---|---|
| `runtime\NPC.FLX` | 1 | 352 people and creatures of 316 bytes each |
| `sappear.flx` | 3764 of 8000 | appearances: tree of parts, meshes, collision |
| `anim.flx` | 857 of 4000 | animations |
| `bitmapsh.flx`, `bitmap16.flx`, `bitmapC.flx` | about 6600 of 8000 | the same textures in 8 bit, 16 bit and compressed form |
| `sdInfo.flx`, `sdInfo16.flx`, `sdInfoC.flx` | - | 48 bytes about each picture |
| `TYPENAME.FLX` | 8192 | volume, picture in the backpack and name of each item type |
| `TRIGGERS.FLX` | 6708 of 10,000 | trigger scripts |
| `activity.flx` | 215 of 352 | daily plans, one record for each person |
| `areas.flx` | 74 of 4096 | trigger and spawn areas |
| `spaces.flx`, `treedat.flx` | 239 of 8192, 65 of 256 | rooms with portals, and search trees for each map |
| `text.flx`, `misctext.flx` | 7656, 340 | texts of the game |
| `BOOKS-EN.FLX` | 460 of 4096 | books, signs, and the lists of goods of shops |
| `sfx.flx`, `Speech.flx`, `music.flx` | 1750, 7010, 40 | sounds |
| `sfxcat`, `sfxtmpl`, `sfxassoc`, `sfxenv` | 105, 491, 281, 26 | which sound belongs to what |

### Other files

| File | Content |
|---|---|
| `TYPES.DAT` | 8 bytes, then 16 bytes for each of 8192 item types |
| `text.dat` | hash table from a text key to the record in `text.flx`, 7649 buckets |
| `dimension.dat` | size and middle of 8000 models, 24 bytes each. If it is missing, it is made again by reading every model (4A1180) |
| `highway.dat` | 149 routes with 815 points for travelers |
| `registry.txt` | a number for each part of a body; plain text |
| `ankh.pal` | the palette of 256 colors |
| `Texture8.N`, `texture16.N` | pictures of whole chunks for the far ground, for maps 9 and 14; read through memory mapping |

### Pictures

Numbers below 8000 come from the file. Numbers from 8000 are made at run time: windows, book pages, made textures (`BitmapFlx::AllocateMemoryBitmap`, 41DE40).

### Texts and languages

English is the default. French and German have their own files and their own speech; six more codes (br, vl, ns, fn, bf, jv) replace the texts, the item names and the interface texts by `Tbrk`, `Tnbrk` and `Mbrk` with the code as extension; by their content these are joke translations. They keep the English books and voices. Any other code gives English (`Language_SetFileNames`, 496E60). A text is found by its English form. The sentence in the program, with the name of the speaker, is the key. The key gives the record of the text, and the same number is the record of the speech (4AF030, 4AF230). If the key is not found, the English sentence is shown without a voice.

## 7. Saved games

`SaveGame::SaveToSlot` (51D250) writes `u9game<n>.tmp` and renames it to `.sav` at the end, so a crash while saving does not destroy the old file. The file is a container:

| Part | Content |
|---|---|
| head | mark `U9:008`, name, description, place, rotation, three camera angles, map, clock |
| picture | 256 x 128 |
| `processes.dat` | the state of the program, see below |
| `diary.txt` | the journal, a plain text file |
| `nonfixed.N` | the objects of every map you have visited; -1 ends the list |

`start.dat` remembers the last slot. Slot 0 is "New game": the program makes it itself.

The world part (`SaveGame::SaveWorld`, 51EC10) contains, in this order: two version numbers, 1024 story flags of one byte each, 512 NPC records, the Avatar's place and armor, clocks, maps, the camera, **all running processes**, the list of loaded chunks, tables of the NPCs, interface, lights, weather, spells, physics, ships and lifts, travelers, NPC brains, the last page read in each book, and the music.

Because all processes are saved, the game continues in the middle of a sword stroke. The loader (`SaveGame::LoadWorld`, 51EFA0) reads a type number, makes an empty object of that class, and lets it read its own data. At the end each process is called once more so that it can find its partners.

Almost every block begins with a version number, and older versions are often still accepted. The two numbers at the very start of `processes.dat` must match exactly (8 and 2); otherwise nothing is loaded. Many end with spare zeros. It seems the team wanted to keep its own saved games alive during development [M].

Saving is refused while some scenes hold a lock.

## 8. Behavior of items: usecode

Each item type has a row of 16 events, and each event can have a C++ function. `Usecode_SendEvent` (624370) looks for it in this order: the type itself, its base type, the base of the base, and so on, and last a default table. So a lamp inherits from the torch.

What the events mean is in [items-and-use.md](mechanics/items-and-use.md#1-how-a-thing-works).

The table is built at the start of the program from 16 lists with 477 functions in 878 entries (`Usecode_BuildHandlerTable`, 623D60). An empty function is not useless: it switches off what the type would inherit.

A handler that needs time starts a process. A door is an `OpenDoorUsecode` process, a windmill is an `AnimateWindmill` process.

An item keeps its state in its flag word. Bit 0x4000 mostly means "on" or "busy", and 0x8000 "moving", "locked" or "second state", but the meaning depends on the type.

## 9. Trigger scripts

The level designers had their own small language. A script is a row of commands of 6 bytes, ended by 0xFF, at most 85 commands. The interpreter is one large function (`Trigger_RunScript`, 54F850).

A script belongs to an object. An object can have four: two for its own events (begin and end of a touch, for example) and two that run when something the script started is done or was blocked. The script selects objects by class, link number and distance, then acts on them: show, hide, move, turn, fade, open, talk, play a movie, change the map, test and set story flags. It can jump, up to 50 times in one run.

Commands that need time become processes, such as `CameraMove`, `ItemMover` or `MapChanger`. When they are done they run the script of the object again. A script that starts another one stores its state in a context, and gets it back later (`TriggerContext`, 549C80).

Where scripts start:

- an area from `areas.flx`. Areas are sorted by distance, and each update stops at the first one the Avatar cannot have reached yet. So standing still costs nothing (412070);
- touching or using an object;
- a conversation, a spell or another script.

## 10. NPCs: brains, legs and daily life

An NPC consists of four layers:

| Layer | Class | Work |
|---|---|---|
| record | `NpcRecord` | 316 bytes: health, attributes, kind, plan. 352 fixed ones and 160 places for spawned copies |
| brain | `AI_Base` and about 60 classes from it | decides what to do |
| legs | `UAMovementCon` | walks, falls, climbs, swims |
| body | `UAAnimCon` | plays the animation |

**The brain.** `NpcManager::CreateAI` (4F5DC0) picks the class by the kind in the record. Each frame every active brain gets an update. It does not move the body. It gives orders, and hears later by callback that the way is blocked, that an animation has reached its point of impact, or that it has ended. Damage is done at an event stored in the animation, not when the swing begins. Which creature does what is in [enemy-ai.md](mechanics/enemy-ai.md).

**The legs.** The controller has a queue of orders: walk, turn, jump, climb. It plans one step at a time. The collision body jumps to the goal of the step at once, and the visible model follows. For the other bodies the new place is taken from that moment. In climbs and jumps the animation itself moves the body, stretched to hit the goal (57CA00).

**The path search.** `NewPathfinder` (501D50, 5030E0) starts straight ahead at once and searches a grid in the background, one cell per frame. When the body is blocked, the search goes on with more cells per frame. The caller limits both numbers. The list of candidates is not kept in strict order, so the way found is not always the shortest (5044F0). See [npc-movement.md](mechanics/npc-movement.md).

**Daily life.** Each person has a plan in `activity.flx`: at this minute, do that. `ActivityManager::Update` (403CB0) looks at 16 records per frame, so each of the 352 comes up every 22 frames. An activity such as "work at the anvil" or "loiter" is a long process that starts short ones: walk, sit, gesture.

**Travel.** People who go to another town follow a highway. In the loaded part of the world they walk. Elsewhere only their coordinates change, in hops of up to 512 units (`HighwayManager::MoveAlongHighway`, 4B5E50).

### Slots of the AI classes

For readers of the source. A **slot** is the byte offset of a virtual function in the vtable. A class changes a behaviour by putting its own
function there. The address is the version of the class in the heading. **[H]**

#### AI_Base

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
| 134, 138 | `ClearEnemyLists` 43CC30, `SuspendCombat` 43EFD0 | forget enemies; end the fight and notice nobody any more (used by the Fog spell through `NpcManager::MakeAllLeaveCombat` (4F9AE0), see [spells.md](mechanics/spells.md)) |
| 13C, 140 | `BuildCandidateList` 43CD30, `WeightCandidates` 43CE60 | who is in range or has attacked it, who counts most |
| 144, 14C | `ExpireAttachments` 43E9A0, `AddTimedAttachment` 43E870 | things that hang on the creature for a while |
| 148, 150 | `NoticeEnemies` 43EAB0, `Update` 43CCA0 | notice test, brain |
| 154, 15C | `IsTouchedBySphere`, `IsTouchingNpc` 43D5D0 | contact tests |
| 160 | `AcceptsTarget` 416BA0 | would let a class refuse a target, but no class uses it |
| 164, 168, 16C | `StartIdleAction` 416BB0, `UpdateIdleAction` 416BC0, `IsIdleActionDone` | behaviour without a fight |

#### AI_Humanoid adds or replaces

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

#### AI_Flying, AI_Fish, AI_Wolf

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

## 11. Animation and models

A model (`Appearance`) is a tree of parts (`ElementInstance`). Each part has a name such as HEAD, a mesh for each level of detail and a rotation. There is no skin that bends over joints: a body is made of stiff pieces.

An animation in `anim.flx` has frames per second, a track for each bone and a list of events with their times. A key holds rotation, position and scale. Only rotations are used, except for the root and the hips, which also take the position (`UAAnimCon::PoseBones`, 55A8B0). Scale is stored but ignored (`Animation::GetBonePose`, 557270).

The controller `UAAnimCon` plays on two halves of the body at once. Two lists of bones divide it, so the legs can walk while the arms strike. For each half there is a present and an incoming animation, and the two are blended (`UAAnimCon::UpdateTracks`, 559CA0). When an animation ends and nothing follows, an idle animation takes over. Loaded animations stay in a cache that starts with 256 places (`AnimationCache::Get`, 410E10).

Special cases:

- The head can be turned to a point on top of the animation. This is how people look at you.
- Clothes, swords and stuck arrows are foreign trees hung under a part (5A8B00).
- Armor is not hung on. The meshes of the body are exchanged for those of a second body that wears the armor, and that body is then deleted (5B7070).
- The winged gargoyle has two controllers, one for the wings and one for the body.
- If a model is not on the screen, its time goes on but its parts are not turned.

Small triangles with a special material are hidden in many models. They are never drawn. Size and type say what they mark: where to sit, where the flame goes, where an effect starts [M] (4AEBD0).

## 12. Collision and physics

**Finding pairs.** Each body puts the ends of its box in x and y into two sorted lists. When a body moves, its ends change places with their neighbors. Only then can a new pair arise or an old one end (`SweepEndpoint::SwapWithPrevious`, 564340). So the cost depends on what moves, not on how much there is. This method is known as sweep and prune.

**Testing pairs.** Shapes are cylinder (people), sphere, mesh and zone (a box that is not solid). A model without its own collision mesh gets a box from a part named COLLISIONBOX. The test first tries the face that was hit last time, then the near ones (`CollisionContact::Test`, 56CB10). The answer is "solid" or "touched only". Touches are kept in a list, and changes in the list become the touch events of items and scripts.

**Lines.** `CollisionBody::CastSphere` (566880) sends a sphere or a line through the world. Line of sight, camera, arrows and the mouse pointer all use it.

**Rigid bodies.** Thrown, falling and floating things have a real solver with mass, spin and contact points (`RigidBody::Update`, 4ED440). A frame is cut into steps of at most 0.2 seconds. If a step ends inside something, it is shortened, down to 1/400 of a second.

**Ships and lifts.** A `MovingSupport` has a list of riders with their places on it. Four kinds exist: lift, floating platform, ship and the disc of the levitation spell. A ship does not know the ground. For it, the ground is the sea level plus a table of waves of 64 x 64 values.

## 13. Drawing a frame

`Camera::DrawFrame` (561D90) works in this order: sky; view and crosshair; models with the ground; effects of weapons; the two lists of windows; debug lines; and last eight full-screen pictures. The eight are used for fades, poison and the darkness of a storm.

`Camera::DrawModels` (55FB40) goes through one list of models. Each must pass some tests:

1. Is it hidden?
2. Is it too small? The radius is compared with the distance.
3. Can it be seen from this room, through the portals?
4. Does its sphere touch the view volume?

Then the level of detail is chosen by distance. Many models exist in several versions with fewer triangles.

There are three limits of sight: a near one, a middle one for things, and a far one for the landscape and for models with a special mark. So a town vanishes earlier than the hill it stands on. The options are FarClippingPlaneDistance, MiddleClippingPlaneDistance and DungeonClippingPlaneDistance. At the helm of a ship you see 1.5 times as far.

When a book or the menu opens, the world is drawn once, read back from the screen and used as a still picture. The book is then a real 3D model in front of it (`Camera::BeginMenuScene`, 561F40).

**Order inside the renderer** (`Rasterizer::FlushQueues`, 5868D0). Triangles are not drawn at once. They are collected by texture and drawn together, because changing the texture was slow:

1. solid triangles and those with holes,
2. lines,
3. translucent triangles, sorted into 32 steps of distance and drawn from far to near (58ADD0),
4. flat pictures for windows,
5. a last pass that adds light above full brightness.

## 14. The renderers

All renderers share the base class `Rasterizer`. `Camera::CreateRenderer` (55E780) picks one by the option Game Rasterizer:

| Value | Renderer | Remark |
|---|---|---|
| 2 | DirectX 7 | falls back to DirectX 6 |
| 3 | Glide, the interface of 3dfx cards | default of the program; `glide2x.dll` is loaded only if it is there |
| 4 | DirectX 6 | |
| - | software | not finished, cannot be chosen, see [UNUSED.md](UNUSED.md#the-software-renderer) |

The two DirectX classes are nearly line-by-line copies of each other. DirectX 7 has one real gain: a whole mesh can go out in one call after its box was tested (59A9A0). In all of them the program moves, lights and projects every point. The light and transform functions of the card are switched off (599910).

**Texture formats.** At the start the program tries which formats the card accepts. Opaque textures, textures with a key color and textures with real transparency are treated apart. Color 254 of the palette is the "hole". Compressed textures (DXT) are used if the option UseCompressedTextures is on. There is no decoder for them in the program; DirectDraw does it.

**Texture memory with DirectX.** The cache has 15 tables, one for each age in frames. A texture that is used moves to the first table. At the end of a frame all tables move on by one, and the last is emptied. So a texture not seen for 15 frames goes out. Its memory is not freed but kept in a spare list for the next texture of the same size, because making new ones was slow (5AA800).

**Texture memory with Glide.** Here the game must manage the memory of the card itself. It divides it into 14 classes of size, and never lets a block cross a border of 2 MB. Busy classes take room from quiet ones (5AB9E0, 5ACC70). An unused function tests the whole structure and knows 18 different faults (5AD320), so it was probably hard to get right [L].

**Lost screen.** When you switch to another program, the renderer goes to sleep: everything is released, and every call returns immediately. When you return it is built again.

**Assembly.** Two parts of the program are hand-written assembly. One is the set of inner loops of the software renderer: about 250 KB, a separate loop for nearly every combination of texture size, color depth and light. The other is the drawing of 2D pictures. The first is dead weight today; the second still draws the windows of the game (`Surface::DrawSprite`, 5E20E0).

## 15. Light, fog, sky and weather

**Light** is computed for each corner of each triangle and stored as a color. A part is lit again only when it or a light near it has moved, or a flame has flickered. The work can be spread over several frames. Four methods exist, from "full brightness" to an exact one that is normally off (4D8D10).

- Lights with a radius are sorted by distance from the camera, and only the nearest 100 count (option MaxCount; `LightManager::InsertLight`, 4DB9B0).
- Sun and moons are lights with a direction. The light of the sun reaches a little around the edge of a body, which looks softer [M].
- There are negative lights, which make a place darker.
- The colors of lamps and torches are fixed in the program, in a big switch over the item type (626780).

**Fog** has curves: constant, linear, exponential, squared, cubed. A table is computed and given to the card; Glide gets 64 values. All renderers use the distances of Glide's table (494A50).

**Weather** (`Weather::Update`, 5B8BA0) has only one storm for the whole world. The storm has a place, a direction and a strength, and it wanders. What you see depends on your distance from it. The spells Fog and Searing Rain do not make weather: they fetch this storm and put it back later.

- Rain is made of 256 single models. Each drop knows from the start where it will land.
- Lightning puts its thunder into a queue, with the time it needs to arrive.
- The sky consists of domes for day, night, twilight and storm, which fade into each other (5BB470). The option HiResSky takes finer ones.
- Each moon is two models, one phase fading into the next.

## 16. Particle effects

The particle system is called Poof in the program. It is one process (type 0x68) that moves all effects in steps of 66 ms, about 15 per second (`Poof::Run`, 50B0B0). This is why effects look a little less smooth than the rest.

An effect is built from:

- a **definition**: what one piece looks like. Model, size, opacity, color, light and sound are each a curve with up to 10 points;
- a **template**: a definition with up to 16 forces, and with other templates that start at the birth, during the life or at the death of a piece;
- **forces**: 55 kinds, with names in the program such as Gravity, Vortex, Attract, Snap to Terrain or Damage. One can even take a screenshot.

There is no file of effects. One very large function builds each effect of the game from its number (`Effect_Build`, 60CBE0). Changing the look of a spell means changing code.

Older kinds of effects live beside Poof: ribbons behind weapons (4E7120), and afterimages, copies of an object that fade in steps of 64 ms (4BCFC0).

## 17. Windows, books and text

Origin called windows in its games "gumps", and so does this program. All derive from `Gump` and form a tree. An event of mouse or key goes down the tree until a window takes it (`Gump::HandleEvent`, 5C4A30). The world view is a gump as well.

Each window draws into its own picture in memory, and only when something has changed. The picture is cut into tiles of at most 256 x 256, which become textures (5085C0). So text on the screen is always made by the processor.

**The interface panel** (`InterfacePanel`) owns the health bar, mana bar, compass, toolbelt and the others. For each it knows whether you have it yet, and whether it is shown. Other parts only report events, such as "healed" or "item taken", and the panel answers with a flash and a sound.

**Books** are the most curious part. The book is an animated 3D model. Its pages are drawn as 2D pictures and put onto the model in place of the textures (`BookGump::RenderPage`, 425200). A mouse click goes the other way: a ray hits a triangle, and the place in the texture gives the point on the page (423D90). Shop, signs, notes, journal and the options menu are the same class with another model. A page is made of 16 kinds of elements: text, link, slider, check box, spell, row of goods and others.

**Text.** There are 19 fonts, each a set of pictures. Texts are stored in 16-bit characters. They can contain control codes for font, color, page and column, and words that are replaced: the name of the Avatar, "he" or "she", "lord" or "lady". Two layout systems exist: `TextLayout` for speech, which breaks lines around rectangles, and `TextPaginator`, a small typesetter with columns, pages, pictures and hyphens for books.

**Windows above people.** Subtitles and answers are windows tied to an object. Each frame they are placed again, and each looks for a spot that does not cover the ones before it.

## 18. Conversations and speech

There is no conversation file. Each of the 247 characters who can talk is a C++ class with one long function: a list of numbered steps. Clicking on a person is the same "use" event as clicking on a door: a table near 7A8FE4 connects the number of the NPC with the function that starts the talk. A step puts lines, an answer menu, an animation or a price into a queue, says which step comes next, and sleeps until all is done (`ConversationProcess::StartStep`, 618430). Lines, answers and gestures are processes of their own (`SayProcess`, `TopicsProcessor`).

If a map script starts a talk, it can name the step to begin with: 2 when the Avatar comes near, 100 and above for scenes. Even some doors are characters, those that ask for a password (697470). A running talk can be saved, but it continues at its step, not at the sentence.

What the game remembers are the story flags, one byte each. Names for 480 of them are still in the program. Trigger scripts can only reach flags below 512; the higher ones mostly note that a text was already written into the journal. The names also show old plans; see [UNUSED.md](UNUSED.md#traces-in-the-data).

The camera shot in a conversation is chosen at random. If the same person goes on speaking, the shot is mostly kept. Otherwise it is a view of both, a close view, or a slow pan or zoom. If something stands in the way, a nearby place is tried, 30 degrees to one side, then to the other, then from behind (61D210, 61CD80).

Speech comes in one of three forms: plain samples, EA-XA (15 bytes become 28 samples), or MicroTalk (432 samples per frame, for the voice only). The mouth moves while the sound plays, but it does not follow the sound (`LipMonitorProcess`, 619330).

## 19. Sound, music and movies

**How a sound is chosen.** An item type points to a template. The template has categories such as "idle", "attack" or "death". A category has several sounds, each with a weight and with hours of the day. So birds sing in the morning without any extra code (531590, 531D60).

**Which sounds you hear.** Each frame the sounds of objects and those at fixed places are sorted by distance. Only the nearest play: the program's default is 5 of each kind; the options NASoundCount and ASoundCount change it, and the options file of the GOG edition does so (`SoundManager::UpdatePlacedSounds`, 536610). The listener is at the Avatar's head, or at the camera during conversations. Changes of position are passed to DirectSound every fourth frame.

**Surroundings.** Each chunk of the ground can start sea, river, swamp, lava or wind. A room has one sound and one echo setting. The echo needs a card with EAX and the option EnableAcoustics. It is off by default in the program, and on in the options file of the GOG edition.

**Music.** Pieces lie in a list by priority. Only the first is heard. When the music of a fight ends, the older piece returns (`SoundManager::StartMusic`, 5393F0).

**Memory.** Effects are kept in a cache of 2 to 6 MB for at most 30 seconds without use. Long sounds and speech are streamed.

**Movies.** The `.dat` files in the movie folder are ordinary video files that DirectShow can play. The program knows 13 names. The movie runs in a window of 640 x 480, while the world stands still (`MovieWindow::PlayFile`, 584A70).

## 20. Input and key commands

Keys do not call functions directly. The game has a list of named commands (`KeyCommandList::RegisterCommands`, 4D2A10), and the file `Default.kmp` says which key belongs to which name. The option Interface/Current_Keymap names the file. It is plain text: one line for each key, in sections (`KeyCommandList::LoadKeymap`, 4D25E0). The section does not matter to the program, only the name. ESC, F1 to F12 and PrintScrn are reserved.

This leaves a door open. More commands are registered than the file mentions, among them cheats of the developers. They are listed in [UNUSED.md](UNUSED.md#commands-you-can-still-switch-on).

Movement keys only set flags: forward, sideways, run. Once per frame `PlayerControl::Update` (5B0E10) turns the flags into orders, for the Avatar, for a ship when you are at the helm, or for the wizard eye. Movement commands are registered twice, with and without Shift, because the table compares the Shift key too.

A hook in Windows blocks the Windows key while the game has the focus (option DisableWinKey; 4A13C0).

To drag an item, the real one is hidden and a translucent copy follows the mouse. When you let go, the program moves it step by step toward the camera until it fits (44E3A0, 44FD80).

## 21. options.ini

About 100 settings are read at the start (`Options::ReadAll`, 4FF450). If a line is missing, the program writes it back with the default. So you can delete the file, and it comes back. The in-game menu shows only a part. Values below are the defaults of the program; the shipped file sets some of them differently.

| Section | Useful or curious keys (default) |
|---|---|
| Performance | FarClippingPlaneDistance (5000), MiddleClippingPlaneDistance (3500), DungeonClippingPlaneDistance (2000), MaxObjCullSize (60), CullStartDist (1000), MaximumPortalRange (1000), MaxMeshesPerFrame (2), MaxInstancesPerFrame (5), MeshCacheMemorySize (6291456), MeshCacheDeadTime (15 frames), DeadPoolSize (32), HiResSky (0), UseTerrainDetailLevels (1), DisplayMetrics (0) |
| Game | Game Rasterizer (3), GameScreenWidth, GameScreenHeight, GameScreenDepth (640, 480, 16), LODScale (1.0), Language (En), StartTimeOfDay (1500), SpeedFactor (1), DefaultToWalking (1), AttackHoldDuration (2000), Start |
| Lighting | Flicker (0), FlickerRange (500), MaxCount (100), SkipFrames (2), LightQuality (2), WaterShading (1), TreeShadows (1) |
| Sound | NASoundCount (5), ASoundCount (5), Enable3D (1), EnableAcoustics (0), SkipFrames (4), SFXCacheSize (3072 KB), three volumes |
| Conversation | EnableAudio (1), EnableText (1), EnableConvoReplies (0) |
| System | TrapErrors (1), ShowErrors (0), WarnSpeedLimits (0), drawCollisionCylinders (0), AutomaticMonoScreen (0) |
| Video | GammaRed, GammaGreen, GammaBlue (1.0), used only with Glide |

Seven keys are read and then never looked at: QuickSpellTargeting, CameraZoom, PoofOptimize, MaxProcessPercent, DeviceName, SoundEnabled and TerrainLODTextures. No other code in the program uses their values, so changing them has no effect [M].

## 22. Debug screens

The developers worked with two monitors. The second was monochrome, on a Hercules card, and the game wrote text to it (`MonoConsole`, 4E5970). On Windows 95 and 98 it writes straight into the memory of that card; Windows NT needs a special driver. These pages exist:

| Page | Content | Can it be opened? |
|---|---|---|
| frame statistics (4E4D30) | frames per second, polygons, textures, objects, chunks, lights, processes | yes: option AutomaticMonoScreen, or the commands next_mono_screen and previous_mono_screen |
| movement and animation | state of one object type | in part: the option MoveSysMonoType chooses the type and the numbers are printed, but the frame with the labels is never drawn |
| particles, weather, spider, rasterizer, texture cache | inner numbers | no |

Three displays for developers can be switched on in `options.ini`: see [UNUSED.md](UNUSED.md).
