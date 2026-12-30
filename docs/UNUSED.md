# What is in the program but not in the game

The program file of Ultima IX: Ascension (version 1.19) holds many things a player never meets: cheats, test keys, half-finished features, parts of the editor, and code samples of Microsoft. This document lists them, says what they did, and what can still be reached. How the engine works is in [ENGINE.md](ENGINE.md), the rules of the game in [mechanics](mechanics/README.md).

**How far to trust this.** Everything was read in the decompiled program and the shipped data. Little was tried in the running game. The statements come from one complete reading of the code; about 85 of them were checked a second time, 7 of those were wrong and have been corrected. A statement without a mark was read directly [H]. **[M]** means the meaning is inferred, **[L]** a guess. "No caller" means: no function calls it, and no table of the program contains its address. Processes are a special case: the loader of saved games can make them, but nothing starts them in play. Addresses are hexadecimal, and most names are ours.

**How to read the size of it.** 1,423 of about 10,100 C++ functions are never used: 157 KB. That is less mysterious than it sounds. Half of them are 60 bytes or shorter. Very many are only spare copies: the compiler put a small function directly into its callers and left the original behind. Such copies are not cut content and are not listed here.

## Contents

1. [What you can still reach](#what-you-can-still-reach)
2. [Test keys that are not connected](#test-keys-that-are-not-connected)
3. [Cut features](#cut-features)
4. [Creatures and NPC code](#creatures-and-npc-code)
5. [Magic](#magic)
6. [The key window and other windows](#the-key-window-and-other-windows)
7. [Debug screens without a switch](#debug-screens-without-a-switch)
8. [The editors](#the-editors)
9. [The software renderer](#the-software-renderer)
10. [Older versions and foreign code](#older-versions-and-foreign-code)
11. [Traces in the data](#traces-in-the-data)

## What you can still reach

No patch is needed for the things in this chapter, only a text editor. Make a copy of the files first. Cheats can break the story: some of them set story flags.

### Commands you can still switch on

The game knows 98 commands by name (`KeyCommandList::RegisterCommands`, 4D2A10). The file `Default.kmp` connects names with keys. In the shipped file, the sections for cheats and code tests are empty, but the commands are still registered, and nothing tests whether this is a developer's version (`KeyCommandList::Dispatch`, 4D3430). So a line such as `ctrl+alt+h = pass_one_hour` works (tried in the running game on 2026-12-26 with other commands of this list, in the original program too). The section does not matter. ESC, F1 to F12 and PrintScrn cannot be used. At the helm of a ship only a few commands are accepted.

**Cheats and tests**

| Command | What it does | Function |
|---|---|---|
| toggle_avatar_invulnerable | switches the Avatar's invulnerability on or off | 49B7C0 |
| toggle_avatar_fly | switches flying on or off | 49B7F0 |
| toggle_avatar_fast | multiplies the speed by the option Game/SpeedFactor. The program's default is 1, which changes nothing. The GOG file says 5 | 584720 |
| recharge_mana | sets the **maximum** mana to 200 and fills it. This is lasting | 5F4360 |
| fill_spellbook | teaches all spells and sets the magic circle to 8 | 42DDA0 |
| spells_0-2, spells_3-5, spells_6-8 | a kit for a mage: takes away what the Avatar carries, gives new gear and a book with the spells of these circles, mana 200, and sets the eight story flags of the freed shrines | 5F4480 |
| pass_one_hour, unpass_one_hour, pass_one_minute, unpass_one_minute | moves the clock forward or back | 49B4B0 |
| sunrise_sunset | switches between 6:30 and 17:30 | 49BBE0 |
| toggle_sun | switches between 10:00 and midnight | 49B430 |
| toggle_storms | starts a storm where you stand, or ends it | 5BE820 |
| toggle_wind | a gust of wind | 49B470 |
| next_mono_screen, previous_mono_screen | both show the frame statistics, the only page left, on the text monitor; needs a second, monochrome screen | 49C300, 49C360 |
| avatar_pathfind | not what the name says: walks the Avatar to five fixed points in Britannia, measures the frame rate and writes it to `c:\pathfind.txt` | 49BCB0 |
| log_camera_items | writes all things in the picture to `camitems.txt`. It is registered in another place | 4A01B0 |

**Camera and engine**

| Command | What it does | Function |
|---|---|---|
| clipping_plane_in, clipping_plane_out, clipping_plane_reset | far limit of sight. The lines are in the shipped file, but switched off by a semicolon | 432DA0, 432E00, 432E90 |
| middle_plane_in, middle_plane_out, middle_plane_reset | limit of sight for things | 432EE0, 432F20, 432F50 |
| camera_way_in | moves the camera close at once; its partner camera_way_out is connected | 4332F0 |
| momentary_camera_mode, pitchlocked, toggle_screen_center | variants of the view | 433800, 49B5E0, 4365E0 |
| exit_to_new_camera, exit_to_old_camera | leave the hand mode | 49B1C0, 49B390 |
| flush_music, flush_spells | stop the music, end the spells. The file `KEYMAP.NEW` in the game folder uses them | 49CC40, 49CC70 |
| mouse_left, mouse_right, mouse_up, mouse_down, mouse_button1, mouse_button2 | moves the pointer with keys | 49AD40 to 49AE80 |
| spin_camera | empty | 433680 |

The opposite exists too. The shipped file connects keys with `yaw_left`, `yaw_right`, `book_next_page` and `book_previous_page`, whose functions are empty (432F80, 432F90, 4D2A00). It also uses `abort_targeting`, for which no command was found. (`toggle_movement_speed` works: `PlayerControl::Init`, 5B2160, registers it with four Shift variants of the movement commands, outside the list of 98.)

### Character files

If the option Start in the section Game of `options.ini` names a file, the game does not load a slot. It reads this file and starts at once (`CharacterFile_Load`, 554160). It is a text file with "Version=100" and sections:

| Section | Content |
|---|---|
| Init | map, x, y, z, direction, day, time, attributes, skills, health, mana |
| Backpack, Toolbelt | up to the full number of slots, each with type, property and value |
| Armor | six levels of armor |
| Interface | which parts of the panel you have |
| Flags | 480 story flags by name |

So a tester could begin anywhere in the story. The other half, which writes such a file from the running game, is complete too (`CharacterFile_Save`, 555B80, option SaveStatePath), but nothing calls it.

### Switches in options.ini

| Key | Effect |
|---|---|
| Performance/DisplayMetrics=1 | a line with frame rate, polygons and texture memory on the screen (5CEAC0) |
| System/WarnSpeedLimits=1 | warning pictures if a scene has too many polygons or meshes (5CE610) |
| System/drawCollisionCylinders=1 | draws the collision cylinders of things |
| System/TintProblemChunkCrossingItems=1 | colors large objects that lack a setting bright green, for the map makers (4CC240) |
| Sound/DebugStreamers=1 | checks in the reader of sounds [M] |
| Demo/testingMoongates=1 | a moongate accepts every mantra, also of places you have not opened yet (`MoongateInputProcessor::Run`, 65BB90) |

testingMoongates is the most useful one for players: with it, all eight gates can be reached from the start, if you know the words.

Seven other keys are read but never used, for example QuickSpellTargeting and SoundEnabled. See [ENGINE.md](ENGINE.md#21-optionsini).

## Test keys that are not connected

These functions are complete, but no command name leads to them. In the original, only a patch of the program could bring them back. In our clang build many of them are on the page "Spicy" of the menu (Ctrl+F11).

| Function | What it did | Address |
|---|---|---|
| `Command_GiveTestEquipment` | the full kit of a tester: attributes and skills 3, armor, sword, shield, bow, 99 arrows, potions, scrolls, 9499 gold, all 47 spells | 49C830, 5AF1C0 |
| `KeyCommand_HealAvatar` | full health | 4F58B0 |
| `KeyCommand_CastSpell` | 45 names such as "cast_stone" and "cast_armageddon": casts the spell without a target | 5F34F0 |
| `Command_TerminateAllSpells` | ends all spells | 49C860 |
| `Debug_PushTarget` | throws the thing under the mouse | 4EDB80 |
| `Debug_TossObjectsNearTarget` | throws everything within 150 units into the air | 4EDC90 |
| `Debug_RunMichaelTest` | "michael_test1" to "michael_test8": effects at the Avatar, pictures, a grid of 25 effects | 4E5000, 4E5210 |
| `Command_StretchAvatar` | not what the name says: colors the Avatar blue | 49BA70 |
| `Command_StepAvatarInSquare` | walks a square | 49B8F0 |
| `Command_ToggleAvatarLight` | a light on the Avatar | 49B650 |
| `Command_ChangeWalkSpeed` | "walkspeed_increase" and "walkspeed_decrease"; by mistake it changes the speed of the mouse | 49C060 |
| `Command_SendEventAround` | sends an event to all torches (type 0x240) within 1000 units; the function for it is called `Light_FlickerInRadius` (628570) | 49C950 |
| `KeyCommand_CycleWeather`, `Command_ChangeSunColor`, `Command_AnimateTestFog` | weather, color of the sun, fog | 5BE7B0, 49C520, 49B410 |
| `Command_SetLightQuality` | four levels of light quality, from "lowest_light_quality" to "high_light_quality". Two of them are rows of a table with 57 combinations of settings | 49C3E0 |
| `Command_CycleFillMode` | textured, solid, wireframe | 49B3D0 |
| `Command_ToggleBoundingSpheres` and three more | circles around models, cylinders of NPCs, places of hits, field of view of NPCs | 49CA50, 49CA80, 49CAB0, 49CAE0 |
| `Spaces_KeyToggle`, `Spaces_KeyTogglePortals` | switch off the hiding of rooms | 53D500, 53D540 |
| `Command_StopSounds`, `Command_DumpSounds` | silence; list of all sounds in `barf.log` | 49C730, 49C760 |
| `Command_ToggleProcessTimes`, `Command_PrintProfile` | time used by each process | 49CD00, 49B490 |
| `KeyCommand_StartTestPath` and two more | place a test path, follow it step by step, delete it | 504EE0, 505030, 505070 |
| `KeyCommand_TestMessageGump`, `KeyCommand_TestBuyMenu`, `KeyCommand_TestShake` | open a message, open a shop, shake the view | 41F4C0, 42E750, 434330 |
| `DebugKey_TestSave`, `DebugKey_TestLoad` | save and load the world alone, in `testsave.dat` | 522200, 522270 |

## Cut features

Ordered by how far they had come.

**Showing off a treasure** (`SpecialTreasureProcess`, 545A50 to 5462B0). When a special treasure was found, the Avatar held it up. A copy rose 30 units in ten seconds in white light, while the camera circled around. The scene is complete, and the loader of saved games still knows it. Nothing starts it.

**Using a key on a lock** (`UseKeyProcess`, 63D070 to 63D2E0). You used the key first; the game asked "Use key on?", and you chose a door or a chest. The key could lock as well as unlock. The list of types contains five kinds of chest. So chests were to have keys of their own [M]. Today the door itself looks for the key. The old code has an error: with a double door, it locks one half and unlocks the other.

**Drinking** (`DrinkPotionProcess::PlayDrinkAnimation`, 62C920). Four animations for drinking a potion are named in the code. A value that is always 0 switches them off, so a potion from the backpack works at once. A potion that lies in the world is used through `PlayerControl::StartUseAnimation` (525A40), which does play the first of the four, for 200 ms.

**Fireball trap** (`FireBallProcess`, 634DA0 to 6351F0). It shot a fireball 2000 units far, which turned away by 135 degrees at a hit. It can be saved and loaded, but no item creates it. Other traps shoot by another way.

**A second moongate** (`GateTeleport`, 65C4B0 to 65C7A0). A full process that moved a traveler, with effects at both ends. A simpler handler replaced it.

**Alchemy with mortar and pestle** (`UseMortarProcess::Run`, 655970). You can still choose a reagent, and the game answers for things that cannot be ground. But all eight reagents give the same item, type 0x56C. It looks like a placeholder [M].

**Telescope** (`Telescope_StoreTarget`, 655700). This function stores a fixed place, 0 degrees north and 0 degrees east, in a telescope. The sextant can print such a number. Nothing calls the function. Perhaps a telescope was to tell you the position of a far place [L].

**Bellows** (`AnimateBellowsProcess::Run`, 655F30). Using bellows starts a process that ends at once. The animation is missing. They also remember that they were used, and never react again.

**Chest of drawers** (`AnimateChestOfFourProcess`, 5E5AD0). A process for a chest with four drawers. It has a name and can be saved, but it does nothing.

**Lightning at the shrine** (62FB70, 62FDD0). The cleansing of a shrine has room for 100 lightning arcs and the code to draw them. Nothing adds one. Other effects took their place.

**Walk to a thing, then use it** (525740, 525F30). The Avatar was to walk to something out of reach and use it on arrival. The end of the walk is written, the start is missing [M].

**Turning parts of a model** (`SMmovSupport`, 62BD80 to 62BFD0). A list of processes that turn single parts of an object. Not used, and it has an endless loop in it.

**Sound of burning lights** (`Light_PlaySound`, 6285E0). Each lamp calls it, but the sound number is "none" and is never set.

**Throwing after a wait** (`WaitToHurl`, 4B3630 to 4B3950). Waits, then throws an object down in a random direction. The loader knows it, nothing creates it.

**Another camera view for two seconds** (`SwitchCameraProcess`, 5E95C0, 5E9620). Never created.

**Place names on the map** (`WorldMapGump::DrawPlaceName`, 5D0860). Writes a text at a point of the world map. Nobody calls it.

**Items that do nothing.** Some items have a handler that is only an empty function: lockpick (63D880), coverstone (639C60), Rune of Compassion (639C40), oil flask (623040), and the touch of an archery target (633400) and of the bridge (63AC00). An empty handler is sometimes meant: it switches off what the item would inherit. For the lockpick it looks like a feature that was dropped [M].

**Movies.** Two of the 13 names of movies are never played: `Column.dat` and `UAStandinLogoTreatment.dat` (585510, 585520). The first is still in the movie folder. The second name suggests a stand-in for a logo, and the file is not shipped.

## Creatures and NPC code

The brain of an NPC is chosen by its "kind", 0 to 63 (`NpcManager::CreateAI`, 4F5DC0). For seven kinds the shipped `NPC.FLX` has no creature:

| Kind | What the program does with it |
|---|---|
| 16, 18, 35 | plain base brain, which does nothing special |
| 26 | the same class as the wolf |
| 43 | the same class as the goat |
| 50 | a class of its own that adds nothing (`AI_Kind50`, 41E730) |
| 63 | a fighter made from the commoner (`AI_UnusedCommoner`, 5B6080) |

Smaller remains:

- `NpcRecord::Resurrect` (4F3600) brings a dead NPC back. No caller.
- A straight walk without a path search exists for creatures. The switch for it is never set (AE7C9C).
- Zhah throws eggs in a straight line. The height of the arc is in the code, with the factor 0 (4A2980).
- The chicken has methods for pecking and for a walk near its home that are not used in this form (437DF0, 437F50).
- The movement controllers of the fish and of the sea serpent share a function that plays a random animation and changes to walking: 5413F0. It is in their virtual function tables, but no call to it was found, and its list of animations is never filled. Perhaps a fish on dry land [L].
- `ByteStat` (4F01E0 to 4F0360) is a class for small values with a maximum. It would suit attributes of a role-playing game. Nothing uses it [M].
- A table with a multiplier for each weapon class and each kind of attack is in the program. Its reader has no caller (`Combat_GetClassModeMultiplier`, 4143D0).

## Magic

Of the 47 numbers in the spell table, 38 have a spell class: 1 to 36, 45 (Armageddon) and 47, a big stone that only Zhah throws. 37 to 44 are the other rituals: Bind (38) is a process of its own (`BindRitual`), the rest are carried out by conversations and objects. 46 marks the failure of a spell. See [spells.md](mechanics/spells.md).

- **Camera moves for casting.** Four exist. One is used by some spells, such as Invisibility and Time Stop (5F2A60). The three others have no caller: the camera follows the effect (5F28A0), stands behind a thing (5F2C60), or looks from the side (5F2EA0). It seems casting was to look more like a film [M].
- **Older names.** The unconnected cast commands (5F34F0) keep names from the time of development: Mana Recover, Berserker, Moongate, Resurrect.
- **Book of rituals.** A function that makes one page for each ritual (427E10) is unused; the same lines stand in another function, so nothing is lost for the player.

## The key window and other windows

**Changing keys in the game** (`CommandListWindow`, 5CECA0 to 5CF6C0). A window titled "Defined Commands" lists all commands by group. You choose one, and the game asks "Enter key for ...". OK and Cancel are there. Only the command that opens it has no caller (`Command_OpenCommandMenu`, 49C160). The gray list box and the scroll bar, in the look of Windows 95 (5D2D00 to 5D4E20), exist for this window alone.

**Asking and waiting.** A loop for windows that block the rest of the game (`GumpDispatcher::RunModal`, 5C4280), a small window with a text and "Cancel" (`WaitDialog::Open`, 4400B0), and the saving of the places of open bags (5C92F0) are unused. Bags remember their place in another way.

## Debug screens without a switch

The developers had a second, monochrome monitor for text. Several pages exist that nothing opens now:

| Page | Address |
|---|---|
| spider: its inner state, with the names of the original source | 4AA290. The part that collects the values still runs in each frame when a giant spider is near (4AA480) |
| particle system | 5138E0 |
| weather | 5BE5C0 |
| rasterizer and texture memory | 594C80, 5AB750, 5AD6A0 |
| labels of the movement page | 583C60 |
| labels of the animation page | 55BA60 |

**Debug drawings.** `DebugDraw_OnKeyCommand` (44C190) switches five kinds of lines: collision, physics, fast areas, walls, path search. The drawing is still called in each frame, but nobody adds a line. The functions that compute circles, cylinders, boxes and axes around creatures (438540 to 438E30) have no caller, and their drawing functions are empty.

**Places of hits.** Every blow that is tested is still put into a list and kept for ten seconds, in the finished game too (`StrikeZoneDebug`, 4F5610, 4F5720). `Camera::DrawStrikeZones` (561B60) can draw the list as circles. Its switch is one of the unconnected keys, `Command_ToggleStrikeZones` (49CAB0).

**Error texts.** Many functions still report errors in words. All texts go to `Debug_Print` (556480), which is empty.

**The PC speaker.** `PcSpeaker_SetTone` (563BD0) makes a tone by writing to the hardware. Under Windows NT and later this would stop the program.

## The editors

The world was made with an editor built from the same source [M]. Large parts of it are still in the game:

| Part | What it could do | Address |
|---|---|---|
| ground | change height, texture and holes of a tile. Three sets of functions, 35 of them unused | 4E0210 to 4E0FF0 |
| objects | write `fixed.N` and `nonfixed.N` back to the data folder (`ObjectStore::SaveStatic`) | 4D0BF0 |
| rooms | copy rooms and walls | 53D5C0, 53DF80 |
| areas | create the file of areas, add and remove boxes | 411C40 |
| scripts | write a trigger script (`TriggerEngine::WriteScript`) | 54A2E0 |
| sounds | add and change templates and categories | 531A70 to 532000 |
| animations | insert keys and events | 556F00 |
| meshes | build a mesh from faces | 577460 |
| weapons | write and read tables for weapons and their place in the hand as text files | 5B6B20 to 5B6EA0 |
| armor | the same for the values of armor | 413E60, 413EE0 |
| options | write all options | 4FF580 |

Many archives are opened for reading only, unless a certain value is set (4970D0). In the shipped program this value is only read. No instruction writes it. It was probably set by the editor [M].

A class for tags on objects (`ObjectTagList`, 5233F0 to 523990) belongs here too, perhaps. The game asks the list in its main paths, but nothing ever adds a tag.

## The software renderer

The largest dead part of the program: a renderer without a 3D card (`SoftwareRasterizer`, 5A2080, and the assembly around it). No code creates it, and one of its functions was never written.

It worked in an unusual way for a PC of that time. Triangles were cut into columns and tiles of 16 x 16 pixels, and the picture was built tile by tile in a small buffer (5A2760, 5A2FB0). A finished tile was copied to the screen. The inner loops are hand-written assembly, one for each combination of texture size, color depth and way of lighting: about 250 KB, more than all other unused code together. Light had no color. For slow machines, pixels could be doubled.

The option for the renderer cannot select it. A patch could not simply switch it on, because it was not finished.

Light tables for it, with 64 levels for each of the 256 colors, can also be built (4390A0, 439180, 439340), without a caller.

## Older versions and foreign code

- **The old ground.** Before the ground was made of meshes, it was drawn tile by tile (`TerrainRenderer::DrawTerrain`, 541E60), with a grid for developers and moving water. The option TerrainGridColor belongs to it and has no effect today.
- **The mouse pointer** once turned step by step toward a new direction (4E7F50, 4E8050). Now it jumps.
- **An older model format**: a tree of parts that find their parent by name (5A4660 to 5A5760).
- **Sound files.** Loaders for `.wav`, `.uxa` and `.umt` (`SoundFile_Create`, 415A50). All sounds are now in archives.
- **An item animation** with seven modes that resembles Ultima VIII (`ShapeAnimation::NextFrame`, 5E5890) [L for the origin].
- **Remains of a larger physics engine**: speed and spin of collision bodies (565460 to 565580), and sliding along several planes (56E280).
- **Microsoft's sample code.** About 55 unused functions from the Direct3D samples of the DirectX kit: matrices, list of devices, textures from BMP and PPM files (443950 to 447E80). A dialog to choose the driver was taken over as well (5B23D0 to 5B2910), and a test for the version of DirectX (4A68C0). The game has its own code for all of this.
- **OFC.** The window library of the developers has dialogs, tool bars, status bars, tooltips and windows inside windows (5D5430 to 5DD470). The game needs the main window and one dialog. About half of the library's functions are not used; the rest was for the tools [M].
- **A window of its own in the Glide file** (5A17B0, 5A18A0): it looks like a small test program for the graphics card [M].

## Traces in the data

**File names without a reader.** The program has a list of names of data files. For these, no code uses the name [M: an access by another way was not found]:

| Name | In the game folder? | Perhaps for |
|---|---|---|
| `shade.tbl`, `shadegry.tbl` | yes | light tables of the software renderer [L] |
| `rgbccube.dat`, `yiqccube.dat` | yes | tables to find the nearest color [L] |
| `eintro.flx`, `eendgame.flx` | no | texts or pictures of intro and end, as in Ultima VIII [L] |
| `credits.dat`, `quotes.dat` | no | now compiled into the program (427650, 427750) |
| `terrain.flx`, `fixed.flx`, `nonfixed.flx`, `collide.flx`, `xform.dat`, `settings.dat` | no | older storage of the world [L] |
| folder `usecode` | no | scripts for items, as in Ultima VII and VIII [L] |

So four files in the folder `static` appear to be unused.

**Names of story flags.** The names of 480 story flags are in the program, for the character files. All functions and all 10,000 trigger records were searched for them: 41 flags are neither set nor tested anywhere. Their names hint at dropped parts of the story: joining the winged gargoyles or the drones (184 to 186), a sister with a harp (21, 169), a note from Aleena (80), a quest about thieves (82), a world map (153, 154), Nameless locked up (203). One flag is honestly called UNUSED_FLAG1 (277). BALORIA_AVAILABLE (307) is set by one script and asked by nobody, and Raven's ship has no such destination. The meaning of the names is inferred [M].

**Talks that cannot be reached.** Some conversations have steps that nothing leads to, for example with Raven, Duncan, Batista, Samhayne and Markus [M: a map script could still start there]. The general record of the Demon Triumvirate (6AAF20) stands beside the one of the real scene (6AB210).

**Archives with room.** The archive of trigger scripts has 10,000 places, of which 6708 are filled. The daily plans have 352 places and 215 plans. One command of the plans (number 8) is never used, and five others only once each.
