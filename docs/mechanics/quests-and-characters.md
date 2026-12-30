# Ultima IX: quests, story and characters

> **Spoilers.** This page tells the whole story of Ultima IX: Ascension, both endings included.

How the program keeps track of the story, what opens what, and who does what. Read out of the conversations in the
program (one state machine for each person) and the scripts of the maps (`static/TRIGGERS.FLX`). The main story has since been run through by a script, in the original and in our clang build; where it showed something else than the code reading, the text was corrected. The rest was not tried in the running game.

Tags: **[H]** read directly in the code or data at the place given; **[M]** read, but the meaning is inferred; **[L]** a guess. A
number in brackets such as (236) is a story flag. Addresses are hexadecimal. A person's conversation is the function
`<Name>ConversationProcess::Run`; the table in [section 12](#12-all-characters) gives every address, so the text often names only the person.
Map numbers are those of the map files; Britannia is map 9.

Contents
1. [The short version](#1-the-short-version)
2. [Story flags and where they live](#2-story-flags-and-where-they-live)
3. [How conversations and maps work together](#3-how-conversations-and-maps-work-together)
4. [The eight virtue quests](#4-the-eight-virtue-quests)
5. [The story line](#5-the-story-line)
6. [Gates: what waits for what](#6-gates-what-waits-for-what)
7. [The companions](#7-the-companions)
8. [Raven and her ship](#8-raven-and-her-ship)
9. [Maximum mana: the hidden measure of goodness](#9-maximum-mana-the-hidden-measure-of-goodness)
10. [Trainers, gifts and tolls](#10-trainers-gifts-and-tolls)
11. [The two endings](#11-the-two-endings)
12. [All characters](#12-all-characters)
13. [Loose ends: flags and scenes that lead nowhere](#13-loose-ends-flags-and-scenes-that-lead-nowhere)

---

## 1. The short version

* The story is about a thousand small numbers, the **flags**. People ask them to decide what to say; scripts on the maps ask them to open doors.
* The main line is eight shrines. Compassion and Humility come first, then Honesty, Justice and Sacrifice. After the voyage to Terfin follow Valor, Honor and Spirituality.
* Raven's ship is the real gate between the chapters. Each harbor has a flag of its own.
* The game never shows a karma number. Your deeds change your **maximum mana** by a point or two.
* There are two endings. One flag decides between them: whether all eight pillars are lit when Armageddon is cast.
* Many flags and scenes are leftovers: 41 named flags are used nowhere, and more than 50 finished scenes are never started.

## 2. Story flags and where they live

A **flag** is one byte in a table of 1024 bytes, so it can hold a number and not only yes or no. `GlobalFlags::Set` (6159F0) writes, `GlobalFlags::Get` (6159D0) reads. **[H]**

| Range | Who uses it |
|---|---|
| 0 to 480 | conversations, scripts and the program. They have names in a table in the program (0x7A35F0) |
| 481 to 511 | no names; conversations, a few map scripts and the program |
| 512 to 769 | conversations; most just remember "this entry is already in the journal". The program itself uses 751 to 753 (areas that forbid some spells) and 766 (wizard eye) |
| the rest | free |

* Conversations use `ConversationProcess::IsFlagSet` (61A7F0), `ConversationProcess::SetFlag` (61A830) and `ConversationProcess::ClearFlag` (61A810).
  `ConversationProcess::AddJournalEntryOnce` (61E160) writes a journal entry and sets its flag, so the entry comes only once.
* Map scripts have a command to set a flag and two to test one. The number has nine bits there: scripts reach only flags 0 to 511 and values 0 to 127.
* The start character file can set the named flags 0 to 479 by name (`CharacterFile_Load` (554160)).

**Flags worth knowing** (the rest are in the sections below)

| Flag | Set by | What depends on it |
|---|---|---|
| 78 BRITANNIA_QUEST_RECEIVED | Lord British | the main quest has begun |
| 2 SHRINE_COMPASSION_CLEANSED, 49 SHRINE_HONESTY_CLEANSED, 117 SHRINE_HONOR_CLEANSED, 123 SHRINE_VALOR_CLEANSED, 164 SHRINE_HUMILITY_CLEANSED, 222 SHRINE_SPIRITUALITY_CLEANSED, 236 SHRINE_SACRIFICE_CLEANSED, 249 SHRINE_JUSTICE_CLEANSED | the shrines | manners of the townspeople, circles of magic, moongates, prices in Minoc |
| 12 DRAWN_TO_TERFIN | Raven, when the ship is drawn to Terfin | second half of the game; stock of the smith of Britain |
| 11 FALSE_AVATAR_REVEALED | Evidious | the false Avatar no longer spoils your name |
| 195 RAVEN_TRIAL_COMPLETE | the trial in Yew | what the whole town says |
| 280 POST_TERFIN | after Terfin | pillars accept sigils (section 11) |
| 292 RAVEN_SHIP_DESTINATION | Raven | where the ship goes (section 8) |
| 302 LIFE_BARRIER_PREPARED | the pillars | which ending |
| 338 GUILD_ACCEPTED, 339 GUILD_REFUSED | map scripts 4240 and 4241 (338), RavenDress (339) | member of the Guild or not |
| 480 AVATARS_VIRTURE | the Gypsy | favored virtue, 0 to 7 |

## 3. How conversations and maps work together

Each talk is a list of numbered states. `Run` carries out one state and picks the next. State 255 shows your choices, 0 ends. **[H]**
The number of the first state tells who started the talk: **[H]** for the numbers, **[M]** for the meaning

| First state | Started by |
|---|---|
| 1 | you speak to the person |
| 2, 3 | you come near, you go away |
| 99 | a beggar speaks to you |
| 100 and more | a scene, started by a map script or by the program |

This also shows which scenes are lost: if no script and no function starts a number, no player has ever seen its text. Section 13 has the list.

* In the other direction a conversation runs a script attached to the person (`ConversationProcess::RunTriggerOfNpc` (61AFE0)). So doors open and people walk away after a talk.
* Hawkwind is also the voice for events: scripts let him speak wherever you are.
* **The time of day does not matter.** Seven characters compare the hour, 0 to 23, with numbers like 1700, so the test always gives the same answer. An eighth, Rupert, only asks whether the hour is 0: your sword is ready at any time except between midnight and one. **[H]**
* Rain does: 15 people have a line for it.
* The place counts in 29 conversations: people speak differently at work, at home or in a cell.

## 4. The eight virtue quests

Each needs a **glyph** (from the column in a dungeon), a **sigil** (a relic that you get from a person or find) and the **mantra**. Put both things at the shrine and speak the
mantra. The table is in story order as far as there is one.

| Virtue | Flag | Mantra | Sigil | How you get it |
|---|---|---|---|---|
| Compassion | 2 | mu | Heart of Compassion | Aidon gives it when his daughter Meribeth is saved (114) |
| Humility | 164 | lum | Crook of Humility | Katrina gives it (412) after wolves (212) and vultures (167) |
| Honesty | 49 | ahm | Writ of Honesty | Batista gives it for his Mage Shield (381) |
| Justice | 249 | beh | Quill of Justice | Eustus gives it after his questions; Vassgralem sends you there (334, 358) |
| Sacrifice | 236 | cah | Tear of Sacrifice | behind the door that Laszlo's Key opens, after the story of the gypsies of Minoc (235) |
| Valor | 123 | ra | Dagger of Valor | behind the demons of Valoria (93) |
| Honor | 117 | summ | Chalice of Honor | found (121), given its power again (127) |
| Spirituality | 222 | om | Ankh | in the castle of Britain: play Stones (the music from Siona) on the harpsichord, and the sandalwood box opens. The Ankh is needed earlier too, to enter the Well of Souls in Skara Brae; the glyph is in the Abyss |

**The scene.** The trigger area of the shrine notices when both things lie in it, and its script starts the scene
(`Usecode_TouchTriggerArea` (632C40), `ShrineCleansing_Start` (630EC0), `ShrineCleansing::Run` (62FF00)). The scene itself starts the shrine's
talk with state 100, the mantra, and 101, the reward. A wrong mantra just ends the talk; you can try again. **[H]**
Numbers of shrines, glyphs and sigils are in [rituals-and-alchemy.md](rituals-and-alchemy.md#6-shrines-glyphs-and-sigils).

**The reward** is the same everywhere: +10 maximum health, +10 maximum mana, and one attribute point of your choice. Some attributes add a bonus of their own: **[H]**

| You choose | Together |
|---|---|
| Strength | +40 health, +10 mana |
| Dexterity | +10 health, +10 mana |
| Intelligence | +10 health, +20 mana |
| all three are already 3 | +10 health, +20 mana |

(`ShrineHumilityConversationProcess::Run` (661250) and the seven others, `NpcRecord::IncreaseStrength` (4F40A0), `NpcRecord::IncreaseIntelligence` (4F4120), `NpcRecord::IncreaseMaxHealth` (4F3FC0).)

## 5. The story line

The flags and who sets them are **[H]**; the order between chapters is partly **[M]**, because several can be done side by side.

**Earth.** Hawkwind leads through the training (213, 214). The Gypsy asks seven questions; the answer is stored in 480 and
decides the first attributes (see [avatar-progression.md](avatar-progression.md#the-start)). Then Lord British receives you (79) and gives the task (78).

**Compassion.** Mayor Aidon's daughter Meribeth is missing (6). Goblins hold her in a camp near Despise. In Despise lies the glyph (3). There you also meet Iolo.
When Meribeth is free (5, 114), her father gives the Heart. The shrine is cleansed (2), and Britain and Paws become kinder.

**Raven.** She saves you from an ambush by Blackthorn (90). Before she takes you to Buccaneer's Den she wants to see a rune as proof (89).

**Buccaneer's Den and Humility.** Samhayne wants the Codex (197, 13). He sends you to New Magincia; the way leads through a tunnel with a
password (387, 200). There Katrina needs help with wolves and vultures. The shrine follows (164).

**Moonglow and Honesty.** You are taken prisoner and lose your goods (378). Free again, you meet Raven in Moonglow; she has betrayed you, explains herself, and offers Moonglow, Minoc and the way to Yew (304, 305, 315). Batista
lost his Mage Shield (47) and gives the Writ for it. Tydus wants the Heartstone and speaks of the Staff of Wisdom (39), which opens the Lyceum (176) with the Oracle. Then the shrine (49).

**Yew and Justice.** The shrines of Honesty, Justice and Sacrifice can be cleansed in any order **[M]**, but Raven is arrested only after Compassion (2) and Honesty (49) and a talk with Lord British (316). Raven is to be judged; flag 15 marks her rescue. Lord British shows a shorter way (353). Grey leads the trial (195), with
Vassgralem, Jean Paul and Raven. Vassgralem wants a Queen Egg (301), gives the Red Lens and tells of the Quill, the mantra and the prison of Wrong (355 to 358).
Eustus tests you with questions about justice (335 to 337). After the shrine (249) Raven's name is cleared (289).

**Minoc and Sacrifice.** People blame the gypsies for everything. Morganna knows the mantra (374). Laszlo gets back his
crystal ball, gives his key and then dies for the others (235). The shrine (236) brings peace and lower prices. After it Raxos gives the key that frees Nicodemus (83).

**Terfin.** On the next voyage the ship is drawn to Terfin, whatever harbor you chose (12; script 4093 changes the destination). The Guardian kills Samhayne and reveals that Raven is his daughter (319, 280). Raven asks for sea charts (199); Keagan sells them (312). With the charts in hand the
Guild makes its offer through Raven in her fine dress (201): go with her and be branded (201, then 338 by a map script) or refuse (339). Then she offers Valoria and Trinsic. Back in Britain the false Avatar, Evidious, is unmasked (11, 409; a map script sets 481).

**Valoria and Valor.** Sergeant Lambert does not believe that you are the Avatar and wants a dragon's head (106, 101), which lies in Destard (227, 232, 144). He also wants the shield of his brother (105). Talk to Sir Eris, Sir Artos and
Meranthon (109, 108, 96) and the traitors show themselves (104). With the tome (97, 103), Lambert and Artos agree to fight (98, 107), and the three demons fall (93). Then the shrine (123).

**Trinsic and Honor.** Dupre is dead. Lucian (436) and Myrea teach you how to call him with his ashes (286, 287); he gives the mantra (126, 350).
You find the chalice (121) and give it its power again (127). With Lucero you close the door of the phase spiders for Virgil (135, 290, 456).
You face the ghosts of the bastion (125). When all three deeds are done, even Vidos believes again (120). Then the shrine (117).

**Skara Brae.** With Valor and Honor cleansed, Hennington reports that the king is missing (314), and Raven sails to Skara Brae. The Ankh lets you into the Well of Souls. Shamino's voice asks for three things (258 to 260): the Bell of Courage
(322), the Book of Truth (323) and the Candle of Love (324). Mathis, Calan, Elizabeth and the Oracle lead to them. The ritual brings Shamino back
(256). He calls Malchir (342, 359), who teaches the ritual of Pyros.

**The Isle of the Avatar and Spirituality.** The ship can reach it now (310). At the bottom of the Abyss (269) Lord British fights Blackthorn and wins. He gives you the Codex and waits until you bring the glyph (341). Back in Britannia he sends you into the Ethereal Void (map 22), where the shrine stands. There Spirituality is cleansed (222); on the Isle of the Avatar the Codex is read (221).

**Good-bye.** Lord British takes the eight runes and says farewell (255). Raven sails to Terfin for the last time (306); the secret entrance shows itself (311). See [section 11](#11-the-two-endings).

## 6. Gates: what waits for what

**[H]** Each line is a test in the program or in a script.

| You want | You need |
|---|---|
| Raven's first trip | show her a rune (89) |
| Raven's arrest (316) | Compassion (2) and Honesty (49), then a talk with Lord British |
| the offer of the Guild | the first voyage to Terfin (12) and the sea charts (312, 250 gold from Keagan; scripts 2729 and 4721) |
| the voyage to Terfin (12) | Honesty (49), Raven free again (289) and Sacrifice (236); Raven must also have offered Yew (315) |
| Raven's trips to Valoria and Trinsic | your answer to the Guild, yes or no (338, 339) |
| New Magincia | the password (200); you must first be looking for it (387) |
| a better stock at Olwyn's in Britain | the voyage to Terfin (12) |
| Hayley's shop | Compassion (2) |
| Nicodemus' shop and the Return ritual | free him (83); Raxos hands over the key only after Sacrifice (236), before that you must take it from Raxos' body |
| lower prices in Minoc | Sacrifice (236) |
| the traitors of Valoria | first talks with Eris, Artos and Meranthon (109, 108, 96) |
| Lambert's help | the head of the dragon (101), his brother's shield (105), the betrayer scene (104) and the tome (103) |
| Artos' help | the betrayer scene (104) and the tome (103) |
| Vidos convinced (120) | ghosts faced (125), Dupre called (126), chalice restored (127) |
| the missing king (314) | Valor (123) and Honor (117) |
| the Rupert sword | Honor (117); before that he cheats you |
| Mariah's Restoration ritual | meet her on map 90 (script 4862), once (515) |
| pillars that light up | after Terfin (280) |
| past the barrier on the last island | all eight sigils in the inventory, so do not leave them at the shrines |
| any training | dexterity as high as the new level |

No talk ever asks for strength, for intelligence or for a certain amount of goodness.

## 7. The companions

The old companions are under the Guardian's influence and wait as enemies in the dungeons. Each can be fought, and most can be spared. **[H]** for the flags, **[M]** for the maps

| Companion | Where | Dead | Otherwise |
|---|---|---|---|
| Iolo | Despise (map 25) | 216 | saved (17): gives his bow and lesson (18) |
| Mariah | Deceit (map 43) | 217 | teaches Restoration later (329) |
| Jaana | Wrong (map 45), as Anaaj | 218 | healer |
| Julia | Covetous (map 19), as Ailuj | 219 | back to Minoc (270) |
| Geoffrey | Destard (map 47) | 220 | spared (372) |
| Dupre | dead from the start | – | his ghost helps with Honor (126) |
| Shamino | dead in Skara Brae | – | brought back by the ritual (256) |

* If a companion is dead, a ghost waits on map 22 (scripts 3396 to 3400). You can be kind or cruel; section 9 says what that costs.
* Killing Iolo costs a point of maximum mana, saving him gives one (scripts 4764 and 4889 on map 25). His wife Gwenno asks about him; hiding his death costs another point.
* After Spirituality (222) the living companions speak like old friends again and go to the columns for the end.

## 8. Raven and her ship

Raven (`RavenConversationProcess::Run` (6760E0)) is the largest conversation of the game. She offers a harbor when its flag is set and she is
not there already. Your choice goes into flag 292; a script does the voyage. The choice counts only while you stand on the ship. **[H]**

| 292 | Harbor | Flag | Opened by |
|---|---|---|---|
| 0 | Britain | – | always |
| 1 | Buccaneer's Den | 303 | Raven, after you showed a rune |
| 2 | Moonglow | 304 | Raven, in the talk about her betrayal |
| 3 | Minoc | 305 | the same talk |
| 4 | Terfin | 306 | Raven, after Lord British's farewell (255) |
| 5 | Valoria | 321 | Raven, after your answer to the Guild |
| 6 | Trinsic | 308 | the same talk |
| 7 | Skara Brae | 309 | Raven, after Valor and Honor |
| 8 | Isle of the Avatar | 310 | map scripts 4119, 6467 and 7043 |

* Yew has a flag as well (315), but it opens no harbor. You walk there.
* When you are taken prisoner, all your goods except enchantments go into Raven's record. She gives them back (`Trigger_SpecialFunction` (548900), functions 12 and 13). The same functions
  serve the prison of Wrong and the fist fights of Phineus.
* She gives the Raven Key.
* Your answers are remembered: you do not trust her (344), you talk of her father (345, 346), you put off an answer (351). They change her lines, not the ending. **[M]**

## 9. Maximum mana: the hidden measure of goodness

There is no karma value. Good and bad deeds change your **maximum mana**, by `ConversationProcess::ChangeMaxMana` (61B070) in talks and by a script command on maps. A gain also adds to the current mana (`NpcRecord::IncreaseMaxMana` (4F3FE0));
a loss stops at 0 (`NpcRecord::DecreaseMaxMana` (4F4030)). **[H]** Two people speak about it: Marna in Moonglow and Altara in Britain.

**In conversations** (all 22 characters; every call was checked) **[H]**

| Character | Function | +1 for | −1 for |
|---|---|---|---|
| Altara | 70B7E0 | thanking her for the advice | calling it a waste of time |
| Alara | 6D5DD0 | promising a potion (never happens: no map starts this scene) | refusing (the same) |
| Anaaj | 6950A0 | | breaking your promise and leaving her in the cell |
| Bane | 66C170 | setting him free | refusing twice |
| Castro | 705920 | setting him free (once) | |
| Duncan | 6C5FD0 | | keeping his dagger |
| Flann | 700C50 | Serpentwyne (once); news of his son | |
| Geoffrey's ghost | 687910 | | an insult |
| Gwenno | 6FF880 | | hiding Iolo's death; a heartless answer |
| Hayley | 6B99A0 | **each** bottle of Serpentwyne, until the voyage to Terfin (12) | |
| Jaana's ghost | 684140 | | not forgiving her |
| Jean Paul | 69DC30 | setting him free | |
| Kimberly | 6F7890 | returning the Cathedral Funds | |
| Sergeant Lambert | 6A7660 | his brother's shield | |
| Lindonia | 6B5170 | | lying about her husband's death |
| Marek | 6803F0 | backing down (once) | choosing the fight |
| Meranthon | 6A97B0 | healing him (once) | |
| Meribeth | 6F0400 | Serpentwyne | |
| Montego | 6DB4F0 | | helping him out of his cell |
| Peg Leg Joe | 6B8620 | a donation (once); the gold is not taken | (lying about money; never works) |
| Renald | 6EA650 | 10 gold (once) | |
| Thadious | 6E5840 | the rescue | |

**By map scripts** (the command that changes the maximum mana) **[H]** for script and amount, **[M]** for the reason

| Change | Script | For |
|---|---|---|
| +5 | 4226 | Meribeth freed from the goblin camp |
| +5 | 4063 | the door of the phase spiders closed |
| +2 | 3069 | the Silver Serpent freed |
| +2 | 7522 | Adreanna's dragon quest finished in Destard |
| +2 | 3680 | the ghost with necklace and bracelet laid to rest |
| +1 | 2406 | Barny's mother saved |
| +1 | 2423 | the water pipe of Paws repaired |
| +1 | 5404 | Dayla has her doll |
| +1 | 4889 | Iolo saved |
| +1 | 6560 | the demons of Valoria slain |
| +1 | 5514 | shackles opened in Destard |
| +1 | 6771, 7337, 1595, 4576, 6835 | Barny; a broken mirror; three events in Ambrosia (maps 40 and 58) |
| −1 | 4764 | Iolo killed |
| −1 | 6768, 6834 | events in Despise and in Ambrosia (map 58) |
| −1 or −2 | 6823 | an event in Despise |
| −100 | 6269 | hangs on Lord British himself. Nothing was found that starts it; perhaps meant for attacking him **[L]** |

**By fighting.** Each blow against one of the peaceful characters costs one point (`AI_Avatar::OnHitLanded` (417020)). **[H]**

**What it is good for.** More mana, that is all. It opens no door and changes no price. Irina the fortune teller (`IrinaConversationProcess::Run` (6CF9F0)) gives one of three answers,
below 20, up to 40, above 40. She reads the *current* mana, so she misjudges anybody who has just cast spells. **[H]** The Gypsy's questions and the shrines change the same number far more than all your deeds together.

**Without limit.** Hayley takes Serpentwyne again and again, one point each, but only until the voyage to Terfin (12); after that the answer is no longer offered. 36 bottles stand on the map of Britannia. The losses can repeat too: Bane, Gwenno, Lindonia and Montego do not remember that they have already cost you a point. **[H]**

## 10. Trainers, gifts and tolls

**Trainers.** The full table with skill, level, need and price is in [avatar-progression.md](avatar-progression.md#3-weapon-skills-and-trainers). For the story these details matter: **[H]**

* **Old Jak** offers training only when your one-handed level is exactly 1, and tells you about missing dexterity only after you agreed (he takes no gold then).
* **Duncan** gives the first two-handed level free, for his dagger.
* **Hawkwind** gives the last two-handed level (script 7529), only at dexterity 3 and two-handed level 2.
* **Iolo** must have been saved (17). **Bakura** wants the Britannian Star, not gold.
* **Phineus** counts his three victories in 160, 161 and 162.

**Gifts and exchanges** **[H]**

| Character | Function | Gives | For |
|---|---|---|---|
| Aidon | 70E360 | Heart of Compassion | his daughter |
| Katrina | 662120 | Crook of Humility | wolves and vultures |
| Batista | 6C7920 | Writ of Honesty | the Mage Shield |
| Eustus | 6A0C90 | Quill of Justice | his questions |
| Vassgralem | 6981C0 | Red Lens | the Queen Egg |
| Laszlo | 6CE220 | 10 gold, later Laszlo's Key | the Blackrock Crystal Ball |
| Raxos | 6CBFE0 | Jail Key | after Sacrifice (236) |
| Nicodemus | 6EEBD0 | Orb of the Moons, Return ritual | his freedom |
| Iolo | 6FDD60 | Iolo's Bow | saving him |
| Sir Reynald | 6A4BD0 | Heirloom Shield | – |
| Adreanna | 66CD30 | Magic Eggshell | Darim's Journal |
| Wislem | 664700 | Sculpture Power Cube, Wislem's Crystal | – |
| Ciara | 6902E0 | Power Cube | the treasure key |
| Thadious | 6E5840 | part of the Kiran Stone | rescuing him |
| Siona | 6E65A0 | Stones Music | – |
| Joshua | 6C4980 | scrolls of Wizard Eye and Infernal Armor | the Sage's Journal |
| Yastar | 6639C0 | bone armor | Nightshade, Silk, Ginseng and three skulls |
| Raven | 6760E0 | Raven Key | – |
| Lydia | 6F1D80 | three apples, but only if you already carry one ([UR-159](../CODE_REVIEW.md#ur-159)) | after Compassion (2) |
| Phillipa | 6BFB10 | full healing | if you are wounded |

**Rituals taught** (`NpcRecord::LearnSpell` (4F3740)) **[H]**

| Number | Teacher | Ritual |
|---|---|---|
| 37 | the shrine of Compassion | placing glyph and sigil |
| 38 | Altomar | binding a spell into the book |
| 39 | Mariah | restoration |
| 40 | Nicodemus | return, with the Orb of the Moons |
| 41 | Myrea | calling Dupre |
| 42 | Shamino's voice | bell, book and candle |
| 43 | Malchir | Pyros |
| 44, 45 | Hawkwind, states 189 and 190 | Barrier of Life and Armageddon. No script starts these states, so nobody teaches them in a talk |

**Tolls, prices and rewards in gold** are in [economy.md](economy.md#7-other-ways-to-spend-gold).

## 11. The two endings

The end takes place on Terfin (map 46). **[H]**

1. Eight pillars stand there. After Terfin's first visit (280), a sigil put on a pillar lights it (`Sigil_PlaceOnPillar` (65ADC0)).
2. Each lit pillar counts the others. When **eight** burn within 3000 units, the barrier is ready and flag 302 is set (`LifeBarrierRitual::Run` (65F0D0)).
3. In the middle of the pillars the game then asks for the words of power of the Barrier of Life. After them the moons fall (224) and leave eight pieces of a blackrock gate.
4. Lay three pieces in the middle, one after another. The first takes you to map 56 and back, the second to map 39 and back (325). At the third the game asks for the words of Armageddon.
5. A script (5005) casts Armageddon. `SpellArmageddon::Run` (645FE0) looks at flag 302:

| Flag 302 | Movie | Ending |
|---|---|---|
| set | 7 | the Guardian is destroyed |
| not set | 6 | the bad end |

Nothing else counts: not your goodness, not your attributes, not which companions are alive, not Raven.

A lever on the same map sets 224 and 302 by itself (script 4325). It looks like a developers' tool. **[M]**

## 12. All characters

209 people with a role of their own, in alphabetical order. Function = address of `<Name>ConversationProcess::Run`. NPC = number of the character's record. "Sets" lists the story flags up to 480 that this conversation can set. The roles
are short summaries **[M]**; flags and things are **[H]**.

| Name | Function | NPC | Role | Sets |
|---|---|---|---|---|
| Adreanna | 66CD30 | 245 | Takes Darim's Journal, gives the Magic Eggshell; asks for the dragon to be stopped (227). | 225, 226, 228, 229 |
| Agmar | 696D00 | 316 | Dark mage who takes the Avatar for Blackthorn; fight (746). | – |
| Aidon | 70E360 | 27 | Mayor of Britain: his daughter is missing (6); gives the Heart of Compassion. | 6, 361 |
| Ailuj | 695E50 | 77 | Dark side of Julia (177, 270, 371, 416); struggle with Julia; may fight. | 177, 270, 371, 416 |
| Alara | 6D5DD0 | 12 | Dying woman: wants a healing potion (274). A change of +1 or -1 is written for her, but no map starts that scene. | 274 |
| Aleena | 70C590 | 22 | Museum keeper: runes and museum (24, 74). | 24, 74 |
| Algar | 6D4CF0 | 30 | Informer: 20 gold for each question (242 to 248). | 242, 243, 244, 245, 246, 247, 248, 454 |
| Altara | 70B7E0 | 91 | Fortune teller. Thanking her gives +1 maximum mana, a rude farewell costs 1 (271 to 273). | 271, 272, 273 |
| Altomar | 70A2D0 | 13 | Magician of Britain: teaches binding spells into the book (ritual 38). | 10, 66, 405 |
| Amande | 6B6DE0 | 90 | Fights with Salvador. | – |
| Amoranth | 709220 | 3 | Monk of the Cathedral of Love; four subjects (395 to 398). | 395, 396, 397, 398 |
| Anaaj | 6950A0 | 179 | Dark side of Jaana, talks through a cell; two paths to a fight. Breaking your promise and leaving her there costs 1 maximum mana (748). | – |
| Aneassa | 6E37D0 | 342 | Tavern of Buccaneer's Den; password and Serpent Venom (388, 425). | 386, 388, 425 |
| Angus | 708090 | 116 | Bar patron with Dara (25, 26, 73, 444). | 25, 26, 73, 444 |
| Aria | 6E34B0 | 347 | Quarrel with Dunston about the snake's venom; both fight. | – |
| Ashling | 6BB8E0 | 270 | Text by Compassion. | – |
| Bailey | 7073D0 | 284 | Outfitter of Britain (27, 399, 415). | 27, 399, 415 |
| Bakura | 693C00 | 99 | Trainer, staff level 3, for the Britannian Star; may fight. | 295, 296, 297 |
| Bane | 66C170 | 249 | Prisoner in Destard. Freed with the Destard Key: +1 maximum mana; refusing help costs 1. | 230, 288, 417 |
| Barny | 6BB370 | 129 | Boy whose mother is in the hands of brigands; hints by 113, 116, 173 (459). | 459 |
| Batista | 6C7920 | 290 | Honesty: takes the Mage Shield, gives the Writ of Honesty. | 46, 47, 70, 71, 381, 408 |
| Bella | 6BAD70 | 174 | In Paws, waits for a valve for the water pipe (19; text by 112). | 19 |
| Bjorn | 6E21B0 | 341 | Friend of Aneassa: sells a password for 50 gold (386, 390, 391, 457). | 386, 390, 391, 392, 457 |
| Blackthorn | 693080 | 161 | Threatens Laszlo and Irina for the lenses; three-way talk. | – |
| Brock | 692730 | 102 | Monk; explains the test of the flame; other text after 275. | – |
| Brutus | 6E17D0 | 346 | Whips Linus; order him to stop: fight. After Humility other text. | – |
| Byron | 6C75B0 | 20 | Lead to the statue cave (38, 48); can call Richter and fight. | 38, 48 |
| Calan | 6919E0 | 113 | Spirit of a thief who must admit three lies (261 to 263), then helps (278, 487). | 261, 262, 263, 278 |
| Cameron | 706B00 | 24 | Gem cutter: takes unpolished ruby, sapphire, emerald (362 to 364) for the lenses; buys gems. | 362, 363, 364 |
| CaptainBill | 7065C0 | 118 | Sailor with Davey and Simon. | – |
| Castro | 705920 | 289 | Treasure hunter in Despise with Felix; Kiran Stone (180, 194, 215). Freed: +1 maximum mana once (769). | 180, 194, 215 |
| Ciara | 6902E0 | 319 | Treasure hunter: takes the Ciara Treasure Key, gives a Power Cube (136 to 138, 445). | 136, 137, 138, 141, 445, 465 |
| CircleStones | 68FF00 | 124 | Word game: the code word opens the moongate. | – |
| Cleo | 68F5B0 | 236 | Woman in a cell who swears innocence and names Smith the horse; free her or not (450, 360). | 360, 450 |
| Colando | 68EFE0 | 235 | Servant of the Guardian who waits for the Avatar; fights at the second talk (516). | – |
| Dara | 704B30 | 101 | Tavern of Britain; asks 75 gold for the false Avatar's debt (28). | 28 |
| Dartane | 66BBC0 | 248 | Wyrmguard; one lie passes, otherwise fight (733). | – |
| Dayla | 6D3EB0 | 41 | Takes her doll (400); hints (234, 418). | 234, 400, 418 |
| DemonTriumvirate | 6AB210 | 333 | Betrayer scene (104), then fight. | 104 |
| Dermot | 703AF0 | 166 | Undertaker who calms restless dead; other text in two regions (406). | 406 |
| Desbet | 6A2AE0 | 173 | Last gargoyle lady after the fall of the dome; may fight; three hints on the queen egg. | – |
| Duncan | 6C5FD0 | 240 | Wants his dagger; trainer, two-handed levels 1 and 2. Keeping the dagger costs 1 maximum mana and leads to a fight. | 35, 36, 45 |
| Dunston | 6E0C70 | 348 | Quarrel with Aria about the snake's venom; both fight. | – |
| Dupre | 6B6730 | 243 | Talk only. | – |
| DupreGhost | 660760 | 244 | Appears after the seance and gives the mantra of Honor. Second visit after the Abyss (269). | 126, 286, 287, 350, 375 |
| Elaina | 6A1C20 | 221 | Talks with Teresa about the pirate's sentence in the Yew trial; two journal hints. | – |
| Elena | 6D32A0 | 25 | Magic shop of Minoc. | – |
| Elizabeth | 68DE50 | 117 | Ghost mother: takes her baby (154B) and finds rest (264, 265, 275). | 264, 265, 275 |
| Ella | 6C5CE0 | 146 | Fights. | – |
| Emile | 6B5F90 | 29 | Drinker in Trinsic's inn (131); text by 117, 120, 121. | 131 |
| Eustus | 6A0C90 | 241 | Judge's tests about justice; wrong answers noted (336, 337); gives the Quill of Justice after 334. | 335, 336, 337 |
| Eve | 68DAF0 | 75 | Fights after one line. | – |
| Evidious | 7029B0 | 286 | The false Avatar: reveals himself (11, 409; 481 by a map script). | 11, 409 |
| Exferlem | 668E70 | 213 | Speaker of the wingless drones in the civil war (202); fights after 189 (468). | 202, 468 |
| FarmerBob | 7019D0 | 49 | Farmer in Paws; one hint (51). | 51 |
| Flann | 700C50 | 100 | Serpentwyne +1 (once, 427) and news of his son +1 (429) maximum mana. | 427, 428, 429 |
| GenericGargoyle | 668B20 | 330 | Hostile, fights at once after the talk. | – |
| GenericGargoyleGuard | 668680 | 61 | Two moods, by 189 (queen helped); may fight. | – |
| GenericGuard | 68C2D0 | 302 | Town guard; text by Compassion (2) and first audience (78). His test of the hour does not work (section 3). | – |
| GenericMiner | 68B890 | 254 | Text by 232 (Wyrmguard). | – |
| GenericMinocGuard | 6D1F10 | 81 | Gate guard: bribe of 10, later 15 gold (380, 467, 735). | 380, 467 |
| GenericPeasantFemale | 68B250 | 303 | Talk only. | – |
| GenericWrongGuard | 68A7F0 | 74 | Fights; other text if a prisoner had been freed (333, never set). | – |
| GeoffreyGhost | 687910 | 177 | Spirit of Geoffrey, if he was killed. An insult costs 1 maximum mana. | – |
| Giovanni | 700740 | 40 | Smith of Britain; sends to Rupert for a Blackrock sword (461, needs 299). | 461 |
| GoblinBoss | 6BA920 | 272 | Fights. | – |
| Grey | 69FCF0 | 233 | Leads the trial scene with Jean Paul, Vassgralem and Raven (195, 289). | 195, 289 |
| Groldek | 686910 | 121 | Servant of Blackthorn; leave or fight (749). | – |
| Grond | 667C00 | 131 | General trader: buys and sells. | 434 |
| Guardian | 686E90 | 160 | The enemy: kills Samhayne, tells of Raven, final talk. | – |
| Gwenno | 6FF880 | 82 | Iolo's wife. Hiding his death or a heartless answer costs 1 maximum mana each (474). | 474 |
| Gypsy | 6881F0 | 98 | Start of the game: seven rounds of questions; 480 = favored virtue. | 69, 433, 480 |
| Hans | 6FF0C0 | 295 | Lighthouse: wants three lenses (55 to 57), pays 100 gold (53, 58). | 53, 58 |
| Harrison | 69F0B0 | 232 | Farmer who accuses the pirate; may attack after the trial (410, 736). | 410 |
| Hawkwind | 684D40 | 215 | Teacher and guide: tutorial (213, 214), two-handed level 3, voice for events anywhere. Many of his lines for places are never started (section 13). | 213, 214 |
| Hayley | 6B99A0 | 246 | Healer of Paws: potions. Each bottle of Serpentwyne gives +1 maximum mana. | – |
| Hennington | 6FE870 | 133 | Servant of Lord British; reports on progress, then that the king is missing (314). | 314 |
| Herzog | 6DFC80 | 339 | General store of Buccaneer's Den, dear (420, 452). | 420, 452 |
| Iolo | 6FDD60 | 55 | Companion: gives his bow, ranged level 3 (18, 62). | 18, 62 |
| Irene | 6D0D70 | 39 | Provisioner of Minoc. | – |
| Irina | 6CF9F0 | 11 | Fortune teller. Her judgement depends on your current mana (limits 20 and 40); ten fortunes at random, without effect. | 379 |
| Jaana | 684780 | 53 | Healer companion; text by Spirituality (222). | – |
| JaanaGhost | 684140 | 153 | Spirit of Jaana, if she was killed. Not forgiving her costs 1 maximum mana. | – |
| Jade | 6DF660 | 189 | Company for 100 gold; other text in region 41. | – |
| James | 69E420 | 228 | Provisioner of Yew; greets guild members differently (196). | – |
| Janus | 6C50A0 | 71 | Speaks in riddles before Honesty, plainly afterwards. | – |
| Jared | 6FC170 | 260 | Talk only. | – |
| Jarlath | 6FB690 | 136 | Hard brother before, mild after Compassion (30, 31). | 30, 31 |
| Jastral | 6FCA70 | 258 | Baker of Britain. | – |
| JeanPaul | 69DC30 | 230 | Locked up in Yew. Freed (449): +1 maximum mana. | 330, 449 |
| Jonah | 6DEC20 | 335 | Sells Ginwoo for half of all gold carried. | – |
| Joshua | 6C4980 | 276 | Takes the Sage's Journal, gives Wizard Eye and Infernal Armor scrolls (41, 42). | 41, 42 |
| Julia | 6839C0 | 80 | Spirit of the companion; text by 222 and 270. | – |
| Katie | 6DDFF0 | 337 | Captive of Montego: letter for Samhayne (148, 149, 472, 514). | 148, 149 |
| Katrina | 662120 | 148 | Herds for Humility: wolves (212) and vultures (167) must be dealt with, then gives the Crook of Humility; tells where to look for the shrine. | 165, 166, 168, 373, 412 |
| Keagan | 6DC480 | 343 | Maps: treasure maps 50, 150, 350 gold; sea chart 250 gold. | 155, 156, 158, 312, 387, 471 |
| Keller | 6FA570 | 257 | Trainer, one-handed level 1; tracks the shrines (299). | 299 |
| Khelereth | 683150 | 305 | Undead mage who offers a place in his army (761). | – |
| Killigan | 6F94C0 | 216 | Mayor's clerk who hides the funds (403, 441). | 403, 441 |
| Kimberly | 6F7890 | 88 | Priestess: gets the Cathedral Funds back, +1 maximum mana (7, 438 to 440). | 7, 60, 61, 438, 439, 440 |
| Landis | 6B5C80 | 311 | Fights. | – |
| Laszlo | 6CE220 | 7 | Takes his crystal ball, gives 10 gold and later Laszlo's Key (237, 238). | 237, 238, 458 |
| Laurana | 6F68D0 | 94 | Speaks about each cleansed shrine (759). | – |
| Leeland | 6C35C0 | 278 | Boy (or liar) who calls for help three times with false alarms (43, 44). | 43, 44 |
| Leon | 6F5A30 | 42 | Bow shop of Britain and trainer, ranged level 1. | 67, 68 |
| Lindonia | 6B5170 | 310 | Wife of Lucero. Lying about her husband's death costs 1 maximum mana. | – |
| Linus | 6DC060 | 345 | Whipped captive, tells about the captain (421, 171). | 421 |
| Liselle | 6AA5A0 | 157 | Wife of the sick Meranthon (393, 432). | 393, 432 |
| LordBritish | 6F2350 | 1 | King: main quest (78, 79), takes the eight runes (255), says which shrine comes next. | 78, 79, 92, 253, 254, 255, 316, 341, 353 |
| Lorence | 6B4410 | 122 | Provisioner of Trinsic (132, 133, 435). | 132, 133, 435 |
| Lothar | 682210 | 306 | Ghost knight who lets nobody pass; can be won over about Gringolet, otherwise fight (142, 143, 484, 744). | 142, 143 |
| Luc | 69D340 | 181 | One journal hint; text by trial. | – |
| Lucero | 6B2E60 | 112 | Paladin who lost his honor; closes the portal at the end (456); talks with Dupre's ghost. | 456 |
| Lucian | 6B2780 | 31 | Tells of Myrea (436). | 436 |
| Lucy | 69C5F0 | 229 | Keeper of the tavern in Yew; witness (205, 206). | 205, 206 |
| Lydia | 6F1D80 | 150 | Gives three apples after Compassion (2), but only to an Avatar who carries one. | – |
| Lyssa | 6816B0 | 104 | Trainer, one-handed level 3, free. | 466 |
| Malchir | 65F9A0 | 126 | Spirit called up by Shamino. Teaches the ritual of Pyros (ritual 43). | – |
| Marek | 6803F0 | 325 | Thug in Trinsic. Backing down gives +1 maximum mana once (767); choosing the fight costs 1. | 384, 385 |
| Margery | 6F17B0 | 261 | Woman in Paws; text by rain. | – |
| Maria | 67F810 | 331 | Woman poisoned by gargoyles who asks for death (533). | – |
| Mariah | 6C22C0 | 65 | Companion and mage: teaches Restoration (ritual 39) when you meet on map 90 (script 4862). Spirituality (222) and the shield (381) only choose the small talk later. | 329, 515 |
| Markus | 6C1460 | 95 | Talk only. | – |
| Marna | 6C0D70 | 279 | Scholar who explains that good deeds raise magic power. | – |
| Mathis | 67E150 | 111 | Ghost of a boy: name, task to visit the ruined village (266, 267, 327, 519). | 266, 267, 327 |
| Meranthon | 6A97B0 | 54 | Mage of Valoria and lover of Liselle: cube and letter (94 to 97, 111, 147). Healing him gives +1 maximum mana (once, 511). | 94, 95, 96, 97, 111, 147 |
| Meribeth | 6F0400 | 223 | The mayor's daughter, kidnapped, later in Paws. Serpentwyne gives +1 maximum mana (462). | 114, 401, 414, 462 |
| Molly | 66B1F0 | 250 | Slave in Destard; asks for help for the captives (231). | 231 |
| Montego | 6DB4F0 | 336 | Pirate: sells Katie's freedom for 3000 gold (332, 419, 451, 514). Helping him out of his cell costs 1 maximum mana. | 332, 419, 451 |
| Morganna | 6CD050 | 62 | Seer of Minoc: mantra of Sacrifice (374), entrance of the column, Covetous (239, 241). | 239, 241, 374, 458, 464 |
| Myrea | 6B1E60 | 70 | Keeper of the shrine of Honor: teaches the ritual that calls Dupre (ritual 41); needs 436. | 437 |
| Nameless | 667200 | 21 | Young gargoyle waiting for execution (382); reacts to 187, 188, 189 and to the cell region 39. | 382 |
| Nicodemus | 6EEBD0 | 259 | Mage of Britain: gives the Orb of the Moons, teaches Return (ritual 40); magic shop. | 84, 86, 326 |
| Nimrond | 6EE190 | 138 | Wants the pipe (115); quest 19 to 20. | 115 |
| OldJak | 6A8D90 | 176 | Shop in Valoria and trainer, one-handed level 2. | – |
| Olsen | 6EDBB0 | 141 | Admirer who chats about fighting styles; sets 252; other text after 269. | 252 |
| Olwyn | 6EBCB0 | 38 | Smith of Britain, wife of Giovanni; stock list changes after 12. | – |
| Omar | 6DAAD0 | 350 | Toll of 50 gold with Gabe, or fight (170, 521). | 170 |
| Ooli | 6ED0F0 | 57 | Goblin prisoner in Despise: free Iolo (17) or fight (88, 518, 520). | 17, 88 |
| Oracle | 6C0030 | 292 | Lyceum of Moonglow: knows about the book and the next place; asks questions back (279). | 279 |
| Orson | 6EC4E0 | 132 | Traveler who shows the way to Despise (52). | 52 |
| Pearli | 6DA5C0 | 338 | Parrot that blabs the guild's secrets; text by 59 and 164. | – |
| PegLegJoe | 6B8620 | 84 | Trainer, staff level 1. Collects donations for Paws: +1 maximum mana once (423), gold is not taken. | 423 |
| Peiter | 6EAEB0 | 226 | Dock worker; news on Raven's rescue (32). | 32 |
| Phillipa | 6BFB10 | 72 | Shop of the Two Moons (reagents, scrolls, potions); heals for free. | – |
| Phineus | 6D9150 | 344 | Trainer, bare hands levels 1 to 3; keeps your goods during the fight. | 370 |
| Questions | 697470 | 238 | Speaking doors (`QuestionsProcess::Run`): five kinds of word question; a right answer runs script 2, a wrong one script 3. | – |
| Raliegh | 69B330 | 231 | Bow shop and trainer, ranged level 2; text by Justice and trial. | 208 |
| Randolas | 6BF100 | 282 | Demon in disguise about Tydus' Heartstone; fights on two paths (740). | – |
| Raphael | 6B11A0 | 312 | Trainer, staff level 2. | – |
| Raven | 6760E0 | 9 | Captain, ally and love story. See section 8. Returns your goods and gives the Raven Key. | 12, 15, 16, 89, 90, 91, 146, 199, 200, 280, 291, 292, 303, 304, 305, 306, 308, 309, 311, 315, 317, 320, 321, 344, 345, 346, 351, 475 |
| RavenDress | 675870 | 114 | Asks the Avatar to join the guild: accepted (201; a map script then sets 338) or refused (339). | 201, 339 |
| Raxos | 6CBFE0 | 26 | Gypsy of Minoc: gives the Jail Key after Sacrifice (236; 455, 463, 745); fights if insulted. | 455, 463 |
| Renald | 6EA650 | 171 | Beggar: 10 gold gives +1 maximum mana once (758). | 33 |
| RestlessSpirit | 674CD0 | 307 | One hint in the journal (532). | – |
| Richard | 6EA050 | 285 | Madman in a cell with the old king's memories; text by 12 and 222. | – |
| Robison | 6E9C20 | 115 | Hermit who throws the Avatar out; second visit fight (732). | – |
| Roprick | 6E97D0 | 135 | Guard who sends the poor to Paws; friendly after Compassion. | – |
| Rupert | 6AFDE0 | 308 | Smith of Trinsic; Blackrock Sword for three Blackrock and 7000 gold. | 130, 300, 453, 460 |
| Salvador | 6AFAC0 | 89 | Fights after the talk. | – |
| Samhayne | 6D7F80 | 36 | Contact in Buccaneer's Den: Codex quest (13), takes Katie's Letter (472). | 13, 197, 268, 472 |
| Saphera | 66A690 | 252 | Wyrmguard in Destard; can be talked round about Bane (232, 233), otherwise fights. | 233 |
| Sarah | 6E8430 | 83 | Keeper of Compassion: seven journal hints on sigil and glyph (63, 65). | 63, 65 |
| Sasha | 6D76A0 | 340 | Takes the Rum and tells about Humility (163, 422). | 163, 422 |
| Sentinel | 674500 | 237 | Watcher of the dead town of Skara Brae; points to the Temple of Souls (377, 479). | 377, 479 |
| Sergio | 6AF050 | 225 | Bow shop of Trinsic (446); allows the target range. | 446 |
| SgtLambert | 6A7660 | 67 | Knight of Valoria: wants the Head of the Dragon and the Heirloom Shield (+1 maximum mana); goes to the demons. | 98, 100, 101, 105, 106, 110 |
| Shamino | 6730F0 | 6 | Companion in the tomb; gives the seance task with Malchir and later joins the end (256, 257, 342). | 257, 342 |
| ShaminoVoice | 671DD0 | 239 | Voice in Skara Brae: asks for Bell, Book and Candle and teaches that ritual (42). | 258, 259, 260 |
| ShrineCompassion | 6E74D0 | 291 | Shrine; the vision also explains glyph and sigil and teaches ritual 37. | 2 |
| ShrineHonesty | 6BDF90 | 294 | Shrine (mantra ahm). | 49 |
| ShrineHonor | 6ADF70 | 313 | Shrine (mantra summ); while 286 is set it shows the scene with Dupre. | 117 |
| ShrineHumility | 661250 | 60 | Shrine (mantra lum): see the shrine table; first reveal 765. | 164 |
| ShrineJustice | 69A4D0 | 51 | Shrine (mantra beh). | 249 |
| ShrineSacrifice | 6CB0F0 | 58 | Shrine (mantra cah). | 236 |
| ShrineSpirituality | 670F40 | 59 | Shrine (mantra om). | 222 |
| ShrineValor | 6A6810 | 68 | Shrine (mantra ra). | 123 |
| Siona | 6E65A0 | 283 | Singer with harpsichord: gives the Stones Music (281, 282, 404), which opens the box with the Ankh. | 281, 282, 404 |
| SirArtos | 6A5BA0 | 180 | Knight; mantra of Valor (376), agrees to fight (107, 108). | 107, 108, 376 |
| SirEris | 6A4F60 | 63 | Knight; first talk 109; starts the betrayer scene when all are met. | 109 |
| SirReynald | 6A4BD0 | 64 | Dying knight, brother of Lambert; gives the Heirloom Shield (478). | 478 |
| SirRobin | 6A3550 | 143 | Knight; text by dragon head and Valor. | – |
| Skeleton1 | 6E61E0 | 262 | Two skeletons quarrel, then fight. | – |
| Stephen | 670640 | 127 | Rude begging child; may start a fight (426). | 426 |
| Sven | 699CB0 | 188 | Yew citizen, sure the pirate will hang (207). | 207 |
| Synnovea | 6AD300 | 309 | Inn of Trinsic: drinks, room key for 150 gold. | – |
| Talornia | 669A90 | 247 | Wyrmguard leader with an offer to change sides; refusing starts the fight (442). | 442 |
| Thadious | 6E5840 | 265 | Man in the wall trap: +1 maximum mana when rescued; gives a part of the Kiran Stone. | 181 |
| TrinsicGenericFemale | 6ACEA0 | 211 | Talk only. | – |
| TrinsicGenericMale | 6ACA10 | 218 | Talk only. | – |
| Tristan | 6B8020 | 268 | Leader of the brigands who hold Wilma; fight (739). | – |
| Tydus | 6BC380 | 273 | Lord of the academy: wants the Heartstone back, tells of the Staff of Wisdom (39, 40, 72, 176). | 39, 40, 72, 176 |
| Tyson | 6E5000 | 256 | Jailer; talks about his prisoner (250, 251, 756). | 250, 251 |
| Ugh | 6B7850 | 269 | Troll at a bridge: 10 gold or fight. | – |
| Umberto | 66FAA0 | 324 | Man bullied by Marek; text by Honor cleansed (117). | – |
| Vaclav | 6CA150 | 23 | Smith of Minoc; prices fall after Sacrifice; sells the Gypsy Breastplate once (477). | 477 |
| Valkadesh | 666380 | 5 | Leader of the winged gargoyles (182, 204, 394); other text at home (region 22). | 182, 204, 394 |
| Vassgralem | 6981C0 | 172 | Gargoyle who lives apart from his people: egg quest, takes the Queen Egg, gives the Red Lens. | 301, 334, 355, 356, 357, 358 |
| Vidos | 6ABEB0 | 321 | Doubter in Trinsic; convinced when all of 125, 126, 127 are set (120). | 120 |
| Virgil | 6AB8B0 | 322 | Asks for a paladin to close the portal of the phase spiders (135). | 135 |
| Voresh | 665720 | 190 | Gargoyle with the temple's history; fights after the dome has fallen (189) (411, 469). | 411, 469 |
| Warrick | 6D6A00 | 349 | Magic arms on Buccaneer's Den (470). Stops trading when the serpent is free (59). | 470 |
| Wilma | 6B7110 | 109 | Hostage of the brigands and mother of Barny; text by region, 174 and 116. | 116 |
| Wislem | 664700 | 10 | Gargoyle scholar: gives the Sculpture Power Cube and, after 189, Wislem's Crystal (430, 431). | 430, 431 |
| WyrmguardDamon | 66E1E0 | 175 | Fights after one line. | – |
| Yastar | 6639C0 | 128 | Makes bone armor from nightshade, silk, ginseng and three special skulls (447, 448). | 447, 448 |
| Yerffoeg | 66EF80 | 52 | Frightened and boastful man; three moods, may fight (372, 476, 742). | 372, 476 |
| YewGenericFemale | 697E80 | 163 | Talk only. | – |
| Zhah | 664370 | 217 | Hostile gargoyle; fights. | – |

**Those who only talk** (no flags, things or fights): WorldTravelerGenericMale (66E4D0), WorldTravelerGenericFemale (66EAB0), RavenCourt (675480), Rand (67DC00), JuliaGhost (6836A0), Geoffrey (687E00), GenericWyrmguard (68A1E0), GenericWrongPrisoner (68A570), GenericPeasantMale (68AD00), GenericGhost2 (68BDD0), GenericGhost1 (68C050), GenericCultMember (68C8E0), GenericChildMale (68CC70), GenericChildFemale (68D2D0), Gendry (68D870), YewGenericMale (697B40), Teresa (699990), SirReynaldGhost (6A4950), GenericDemonTriumvirate (6AAF20), Tommy (6BDCA0), Richter (6BEE80), MoonglowGenericFemale (6C0A30), MariahGhost (6C1DE0), Linda (6C3310), Kyra (6C45F0), Hairam (6C5940), MinocGenericGypsyMale (6CDAE0), MinocGenericGypsyFemale (6CDE80), Gabe (6E0680), Fitz (6E0970), BucDenGenericPirateMale (6E11A0), BucDenGenericPirateFemale (6E14B0), Skeleton2 (6E5F50), Simon (6E7240), IoloGhost (6FD890), Felix (7016E0), Elva (7037C0), Davey (7048B0).

## 13. Loose ends: flags and scenes that lead nowhere

Found by comparing all conversations, all functions and all map scripts. A flag counts as set only if some place in the game can set it. **[H]**

**Asked, but never set** (the answer is always no)

| Flag | Asked by | So this never happens |
|---|---|---|
| 0 GLOBAL_TRIGGER_TEST | Rupert, three scripts | a test flag |
| 22 ALEENA_GAVE_HARP | Algar | his last remark when all is asked |
| 23 AVATAR_STOLE_MONEY | Killigan | his reaction to a theft |
| 29 FIRST_BARMAID_CONVO1 | Dara | one scene of the second half can repeat |
| 75 ALEENA_KNOWS_AVATAR | Aleena | a personal good-bye |
| 77 AVATAR_BEEN_TO_SHRINE | Sarah | she forgets that you were at the shrine |
| 99 RAVEN_KILLED_HAYS | Sergeant Lambert | a remark about Raven |
| 139 FOUND_TREASURE_ROOM, 140 KNOWS_ABOUT_CUBE | Ciara | two answers about the treasure room and the cube |
| 153 NEED_WORLD_MAP | a script | – |
| 223 ENDGAME_READY | three scripts on map 39 | – |
| 268 | Samhayne | his later offer never comes |
| 283 PLAYED_HARPSICHORD | Siona | a different line about playing the harpsichord |
| 333 FREED_WRONG_PRISONER | guards of Wrong | they know that you freed somebody |
| 389 BJORN_NO_TELL_C | Bjorn | a greeting of its own |
| 402 KIMBERLY_MONEY_QUEST_COMPLETED_C | Aidon | he goes on offering the subject of the money |
| 419 | Montego | he never behaves as a freed man |
| 443 RAPHAEL_NAME_KNOWN_C | Raphael | you can never ask for the name |
| 473 GWENNO_MET_C | Gwenno | her first greeting repeats |
| 755 | Ugh | the troll asks for the toll each time |

Three more flags block themselves: Kimberly (61), Orson (52) and Tyson (756) set a flag only if it is set already.

**Set, but never asked.** 1 AleenaMetAvatarTest, 14 MAYORDAUGHTER_IN_PAWS, 85 AVATAR_BRANDED, 91 MET_RAVEN, 92 BRITANNIA_QUEST_REFUSED, 128 CHALICE_PLACED, 132 LORENCE_KNOWS_AVATAR, 141 NO_HELP_CIARA, 148 LETTER_QUEST_RECEIVED, 152 ACCEPTED_GUILD, 158 BOUGHT_SECOND_MAP, 172 MAYOR_RETURNED_TO_BRITAIN, 198 BRANDING_COMPLETE, 204 VALKADESH_HOME_CONVO, 214 HAS_ALL_TUTORIAL_ITEMS, 239 KNOWS_OF_GLYPH_COVETUS, 241 KNOWS_OF_COLUMN, 265 HEARS_BABY, 267 SENT_TO_VILLAGE, 291 PROOF_QUEST_REFUSED, 307 BALORIA_AVAILABLE, 317 FIRST_BUCCDEN_CONVO, 325 MOONS_MISSED, 329 KNOWS_RESTORATION_RITUAL, 337 ONE_EUSTUS_QUESTION_WRONG, 360 DID_NOT_FREE_CLEO, 375 KNOWS_HONOR_MANTRA, 376 KNOWS_VALOR_MANTRA, 377 KNOWS_SPIRITUALITY_MANTRA, 378 RAVEN_HAS_THE_AVATARS_STUFF, 392 BJORN_NO_NAME_C, 406 DERMOT_NAME_KNOWN_C.

**Named, but used nowhere** (41). 4 COMPASSION_SIGIL_ACQUIRED, 9 FIRST_MAGICSHOP_CUSTOMER_CONVO, 21 HARP_QUEST_RECEIVED, 34 FIRST_SARAH_CONVO, 37 TRAINED_BY_DUNCAN, 50 AVATAR_HAS_HEARTSTONE, 80 ALEENA_GAVE_NOTE, 82 RECEIVED_THIEVES_QUEST, 118 TRAINED_BY_RAPHAEL, 124 BEFORE_CLEAR_GENERATOR, 129 KNOWS_ABOUT_SEANCE_BOOK, 134 TRINSIC_HONOR_LOST, 154 HAS_WORLD_MAP, 159 FIRST_PHINEUS_CONVO, 169 TALKED_TO_SISTER_ABOUT_HARP, 183 FIRST_VALKADESH_CONVO, 184 AGREES_TO_JOIN_WINGED, 185 AGREES_TO_JOIN_DRONES, 186 WINGED_MEDALLION_GIVEN, 190 WISLEM_DEAD, 191 FIRST_WISLEM_CONVO, 192 SPOKE_TO_EXFERLEM, 193 SPOKE_TO_VORESH, 203 NAMELESS_LOCKED_UP, 240 KNOWS_MANTRA_SACRIFICE, 276 FIRST_CLICK_ON_DOOR, 277 UNUSED_FLAG1, 284 TRAINED_LEVEL1_ARCHERY, 285 TRAINED_LEVEL3_ARCHERY, 293 TRAINED_LEVEL1_STAFF, 294 TRAINED_LEVEL2_STAFF, 298 LYSSA_TRAINED_AVATAR, 313 HONOR_VALOR_CLEANSED, 318 KNOWS_JUSTICE_MANTRA, 340 FIRST_AFTER_CONVO, 343 MALCHIR_SUMMON_COMPLETE, 352 READ_JORDAN_JOURNAL, 354 POST_TRIAL_HOUSE_CONVO, 383 JADE_PARTIED_WITH_AVATAR_C, 413 SAPHERA_PISSED_C, 424 LUC_NAME_KNOWN_C. Some of the names hint at plans: a quest with a harp, a quest of the thieves, joining either side of the gargoyles with a medallion as sign.

**Only for tests** **[M]**: 307 BALORIA_AVAILABLE is set by one lever on Britannia that opens every harbor at once; 365 to 368 switch off one element of magic, but only by levers on a test map (369, all magic, is really used).

**Scenes that nobody starts** (states of 99 and more with text, but no script or function that begins there)

| Character | States |
|---|---|
| Hawkwind | 150, 158, 159, 164 to 183 (a remark on arrival for towns and dungeons), 189, 190 |
| Raven | 102, 116, 133, 148 |
| Guardian | 105, 106, 111 |
| Meranthon | 101, 106 |
| Lord British | 100, 105 |
| Alara | 100, 101 |
| Phineus | 104 |
| Castro, Ooli, DemonTriumvirate | 103 |
| Guards of Wrong, RavenDress | 101 |
| Luc, James, Harrison, Sergio, Hayley, Tydus, guards of Minoc, Elena, Jade, Bailey, gargoyle guards | 100 |
| Renald | 99 |

Inside normal talks there are more dead ends: states that no answer leads to, for example in the conversations of Raven (64, 75, 76), Batista (8, 35, 40, 41, 48), Markus (5, 7 to 10), Samhayne (6, 7, 18, 20), Tydus (16, 41), Castro (11, 13) and Rupert (9, 26).

**The other way round:** twelve times a map starts a scene that was never written, and nothing happens: Hawkwind 119, Guardian 104, Blackthorn 103, Barny 101, GenericPeasantFemale 100 and 101 (their lines exist, but stand inside the wrong `switch`, so they are never reached), and state 100 of Lyssa, Lindonia, Joshua, Herzog, Margery and Amoranth.
