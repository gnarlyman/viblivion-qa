# AI-379: a character that looks after itself from the new game on

**Status: OPEN, first character playing (`life_01`, since 2026-12-24).**

The user: "start a new game and monitor the agent as it progresses. See if it can effectively beat the Kvatch main quest, with
minimal influence. [...] It should seek work on its own, train itself, obtain survival things like equipment, potions, and repair
hammers, on its own. It should maintain its things using gold and skill. It should progress quest lines, and main quests as
appropriate. If it dies, thats ok, it should load and try to solve the issue or do something else and come back later."

Shara (`nat_01`) got through Kvatch, but I started each of her 77 sessions by hand, chose the save and changed the goal.

## The career (`play/career.py`)

`vibqa play career <name> --build-id <n>` plays one character part after part:

`new_game` → `deliver_amulet` → `prepare_kvatch` → `kvatch_sigil` → `find_heir` → `weynon_priory` → `own_life`

| How a session ended | What comes next |
|---|---|
| The part is done | The next part, from its last save |
| The story parts are over | `own_life`: quests of her own choice, the main quest among them. Each time it is done, the same again with a higher bar |
| Out of decisions or time | The same part goes on |
| Death, stall | An earlier save. Each save is tried once, then the one before it. After two losses in one place, not a save inside that place. After two without her gear, one from when she still had it |
| Three losses in one place, or six in one part of the story | The part is set aside. She goes back to preparing from before it, aims 18 health higher, and then tries again |
| The harness or the model broke | The same save again. Three in a row without a new save end the career |
| Stopped by hand | The career ends. The same command goes on where it was |

- After a loss she is told where it was and who was near (`lost_before`): at the start, and whenever she is back in that place,
  until she is two levels further.
- The state is `ai_sessions/_careers/<name>/career.jsonl`, one line for every step; the last one counts. Each launch plays on a
  copy of the code, so edits do not reach a running game. A new launch takes the current code.
- The character is a file (`play/characters/knight.json`): who she is, and a few words for each part.
- The combat settings the Kvatch runs passed with are in `knowledge/duel/`. Before, they lived in untracked folders only.

## `life_01`, session by session

| Session | Part | End | What happened |
|---|---|---|---|
| `001` | Tutorial | Outside, 280 decisions, 55 min | Made Mazgra as told: Orc, The Lady, the custom class. 28 kills, no death. She said she was done one frame after leaving, and the check for it missed her exit: fixed |
| `003` | Amulet | Delivered, 28 decisions, 6 min | Weynon Priory by the map, talked to Jauffre, put the part behind her |
| `004`, `005` | Getting ready | Stopped to load fixes, 6 decisions | |
| `006` | Getting ready | Stopped to load fixes, 162 decisions, 49 min | Jauffre's gift, both guilds, free tools and hammers, the guild's steel armor in Leyawiin, spare gear sold twice, first bandit cave. No death. She chose every step herself |
| `007` | Getting ready | Stopped to load fixes, 29 decisions | Went on with the code for unlocked chests and long rides |
| `008` | Getting ready | The game crashed, 35 decisions | [G-198](../G-198/README.md), a fault of the game. The career took the last save and went on by itself |
| `009` | Getting ready | Stopped to load fixes, 109 decisions, 35 min | Fort Blueblood, Telepe, Onyx Caverns. Level 2 with the full +5 in Endurance, Willpower and Intelligence. [AI-382](../AI-382/README.md) comes from here |
| `010` | Getting ready | Stopped to load fixes, 34 decisions | Practised healing until she could learn Heal Major Wounds, then bought it and Protect in Cheydinhal, from Chorrol with one request |
| `011` | Getting ready | Stopped to load fixes, 139 decisions, 42 min | Crumbling Mine: four bandits, two drawn out one by one through a doorway. Brewed to Alchemy 20, trained Block on rats, mended her own gear, and had two diseases cured, the second a day after the first because an altar blesses once a day. 14 kills, no death |
| `012` | Getting ready | Stopped to load fixes, 132 decisions, 34 min | Broken Promises Cave and Crumbling Mine again. One level, 15 skill gains, 8 kills, +258 gold, no death |
| `013` | Getting ready | Stopped to load fixes, 29 decisions, 24 min | Two bandits in Crumbling Mine. Practice there was blocked by one she could not see, so she went to Chorrol for it. Nine skill gains |
| `014` | Getting ready | Stopped to load fixes, 238 decisions | Broken Promises Cave and Fort Wooden Hand in part, "Fingers of the Mountain" begun, a paid repair and ten hammers. 18 skill gains |
| `015` | Getting ready | Stopped to load fixes, 109 decisions, 26 min | Fort Strand: beat the marauder chief Bjalfi, and took Steel Gauntlets and the mace Rockshatter from him. 13 kills, 11 skill gains |
| `016` | Getting ready | Stopped to load fixes, 88 decisions, 29 min | Level 4. 8 skill gains, 3 kills, no death |
| `017` | Getting ready | Stopped to load fixes, 44 decisions, 34 min | Herbs near Kvatch by one request, the refugees' stories, the shield shop in the Imperial City, and healing practice. 7 skill gains |
| `018` | Getting ready | Stopped to load fixes, 159 decisions, 45 min | 14 kills, 14 skill gains, +226 gold |
| `019` | Getting ready | Stopped to load fixes, 10 decisions | |
| `020` | Getting ready | Stopped to load fixes, 95 decisions, 26 min | "Fingers of the Mountain" finished at Cloud Top. Black Rock Caverns with its ringleader, and most of Broken Promises Cave. 14 kills, 8 skill gains, no death |
| `021` | Getting ready | Playing | |

A second game, `onward_try`, tries the same code on another save of the same start: Protect learned, one Fighters Guild
contract done and paid, level 2 with the full +5 in Endurance, Willpower and Intelligence. No death in 210 decisions. Then
she drowned in the well of the Mages Guild in Cheydinhal ([AI-381](../AI-381/README.md)). The career took an earlier save and
went on by itself, and she left the well alone. In 245 decisions since then she earned the recommendation of the Mages Guild in
Chorrol, bought a steel shield, sold her brews and spare armor in the Imperial City, and did not die. Session `009` brought a
level and 19 skill gains in 63 decisions. In `010` she sold what she did not need, brewed 15 potions, took on the recommendation of
the Mages Guild in Anvil, and got stuck at Quill-Weave's confession in "A Rat Problem", some 60 decisions. In `011`, with that
fixed, she finished the contract and took the next one, "The Unfortunate Shopkeeper", and finished that too. In `013` she
gathered and brewed 23 healing potions, 20 of them in three requests, won the last Endurance gain in a fight at Fort Strand,
earned the level with an Illusion spell, found a free bed at the Kvatch camp, and took +5 in Endurance, Willpower and Intelligence.
Sessions `014` to `016` brought 16 skill gains in 176 decisions. She took on "The Killing Field" and brought the Jemane brothers
together in "Separated at Birth".

A third game, `shara_after`, plays the parts behind the gate from the save in which Shara had closed it:

| Session | Part | End | What happened |
|---|---|---|---|
| `001` | Finding the heir | Stopped, 82 decisions | I had named the wrong part: she still carried the Amulet. The save now decides |
| `002` | Amulet | Delivered, 17 decisions | The career went on to the heir by itself |
| `003` | Finding the heir | Stopped, 1 decision | A conversation opened on the last frame of a step, and she turned on the spot for two minutes. Fixed |
| `004` | Finding the heir | Done, 28 decisions | Martin agreed to come. Eight decisions went into looking for Savlian Matius ([AI-383](../AI-383/README.md)) |
| `005` | Weynon Priory | Stopped to load fixes, 13 decisions | On the road with Martin, on foot |
| `006` | Weynon Priory | Out of the gate at 80 decisions | Three Mythic Dawn agents killed at the priory, Jauffre found, and with him and Martin to Cloud Ruler Temple by the map |
| `007` | Weynon Priory | Stopped to load fixes, 0 decisions | |
| `008` | Weynon Priory | Done, 12 decisions | Heard Martin's speech to the Blades and talked to him. The priory is finished, and the career went on to a life of her own |
| `009` | Own life | Stopped to load fixes, 57 decisions | Brewed 29 potions, joined the Blades, asked about the Amulet, took the map to the Imperial City and found Baurus. Then she could not get up from her stool: [AI-384](../AI-384/README.md) |
| `010` | Own life | Stalled, 11 decisions | Looked for a free stool by eye. `sit` does that now |
| `011` | Own life | Stopped to load fixes, 13 decisions | |
| `012` | Own life | Stopped to load fixes, 225 decisions, 37 min | Sat down beside Baurus, killed the agent who followed him, and brought the first book to Tar-Meena at the Arcane University. She gave her the second. Phintias sent her on to Gwinas, she waited an hour for him, let him buy his book, and talked him into giving her the third. In the ambush in the sewers the harness refused her attack on Raven Camoran, and Baurus died. She has the fourth book |
| `013` | Own life | Stopped to load fixes, 135 decisions, 30 min | Read the riddle of the four books by herself and stood at the tomb in Green Emperor Way at noon: "Dagon Shrine" began. She put it in the log, talked Countess Valga round, and began "Canvas the Castle" |
| `014` | Own life | Stopped to load fixes, 401 decisions | Questioned the people of Castle Chorrol, joined the Fighters Guild, finished "A Rat Problem" and was promoted. Killed the three burglars of "The Unfortunate Shopkeeper" |
| `015` | Own life | Stopped to load fixes | Paid for the burglars. "Canvas the Castle" worked out by herself: Orok's account, the carpet, the hidden painting, the lectern, and Chanel's confession. No earlier character had solved it alone |
| `016`, `017` | Own life | Stopped to load fixes, 119 decisions, 28 min | "The Siren's Deception" begun in Anvil. Asked around until Maelona's answer moved it on. +580 gold |
| `018` | Own life | Stopped to load fixes, 169 decisions, 22 min | Finished "The Siren's Deception" alone: Gweden Farm, the trapdoor, five kills, the reward. Then 60 decisions on her carry weight: see the end of the next table |
| `019`, `020` | Own life | No start | My mistake in the world index. Fixed |
| `021` | Own life | "Goal met" after 5 decisions | With 50 spare weight enough she was ready for a hard fight, and that ended the part. A life of her own has no end now (`judge.judge_ready`). She had chosen "The Battle for Castle Kvatch" by herself |
| `022` | Own life | No start | |
| `023`, `024`, `025` | Own life | Stopped to load fixes, 150 decisions, 40 min | "The Battle for Castle Kvatch": the passage, the gate, the courtyard and the Great Hall, where she had to leave Savlian to five enemies. 18 kills |
| `026` | Own life | Stopped to load fixes, 85 decisions, 19 min | Killed the three Flame Atronachs one at a time, found the Count and brought Savlian his ring. Then a level in Anvil with +5 in Endurance and Willpower |
| `027` | Own life | Stopped to load fixes, 91 decisions, 21 min | "The Desolate Mine": weapons for three guild members, eight goblins, paid. One level |
| `028` | Own life | Stopped to load fixes, 75 decisions, 15 min | "Separated at Birth" finished. Asked three people about the family home Weatherleah, and killed two of its ogres on the way there |
| `029` | Own life | Playing | |

## Inefficiencies seen

| Seen | Issue |
|---|---|
| Prison cell: 14 decisions of stepping about until the guards' scene went on. She stood off to the side of the gate | The walkthrough now says where to stand |
| One decision for each door, 41 percent of all went into getting about | [AI-380](../AI-380/README.md) |
| One decision for each tutorial notice with a single button | [AI-380](../AI-380/README.md) |
| Fast travel by hand in the story parts, five times in a ring | [AI-380](../AI-380/README.md) |
| Selling the first set of armor piece by piece, 13 decisions | [AI-380](../AI-380/README.md) |
| Birthsign menu: the first click on The Lady gave The Apprentice, 4 decisions more | Open |
| 16 of 82 guarded fights stopped on a ten second limit with the foe nearly dead, 15 went on with the same attack | The limit now counts from the foe's last wound, while she is healthy |
| A locked gate she had the key for: 4 decisions | [AI-380](../AI-380/README.md) |
| A `done` that the game does not confirm ended the session, and the career would have played the same part again | Refused once, with the reason |
| A deer ended two walks as an "enemy": it is on the game's list for a moment and then runs | Whoever runs no combat package is no enemy (`reach.py`). All 933 enemies of 147 sessions ran one, the 15 that never did were deer |
| Jauffre gave her his chest (iron armor, two healing potions, steel weapons), and `loot` never offered it: the house belongs to the priory | What a script can hand to the player counts as nobody's until she looks at it (`world.py`). 60 places: rented beds, houses for sale, rewards |
| Every survey in a cave told of ruined chapels, because the game marks a picked mushroom as destroyed too | Only an altar brings that note |
| Deetsan: "Find me when Falcar's not around". `ask` never raised a topic twice, so she did it by hand, 7 decisions | `ask` raises work again after an hour |
| Waiting for an hour of the day: menu, slider, button, three decisions, 18 times in 5,462 | `wait_hour` with `until` was there, and the prompt named the menu instead. `survey "living Name"` now also tells the daily routine of someone who is present |
| A search for Vilena Donton gave eight doors and rooms of her house, all nearer than her guild: 12 decisions up to her locked bedroom | Whoever has that very name comes first |
| Six notices from the add-ons after the Emperor's death, each a decision and a new walk | [AI-380](../AI-380/README.md) |
| Six plants behind a garden wall in Leyawiin, six seconds of climbing each | `gather` ends after 600 frames walked for nothing in a row, like the room search |
| A bandit came for her in Undertow Cavern, and the walk to a chest went on twice by itself. He had the first hit | The reflex that runs on past an enemy is for doors and quest goals. A chest or a loose thing is none (`reflex.py`). 4 of 19 such runs went to a chest |
| `loot` in the Leyawiin guild house stopped after four chests behind one locked door, a step each, next to the free steel armor. Once she had picked the lock it said "nothing more here": 6 decisions to take the pieces by name | A search ends after 600 frames of walking for nothing, not after four places. What a locked door hid counts again once the door stands open. A room is done only when nothing is left in it (`loot.py`) |
| Over the weight limit after taking a named piece: inventory, three scrolls, drop, close, 6 decisions | Open. The room search puts new pieces on and keeps the weight, so it should come up less |
| From Chorrol to the guild house in Leyawiin on foot, three minutes of road and only a fifth of the way there. The same from Cheydinhal to a cave near Leyawiin she had been in. `travel` took the map for shops and services only | For any place, `travel` takes the map to the visited stop nearest to it, when that spares at least 12,000 units (half a minute of walking). It also does so inside a walled city |
| Two minutes of turning on the spot: a conversation had opened on the last frame of a step, and the walk only looked at why the step had ended | Every walk now looks at whether a menu or a conversation is open (`skills.interrupted`) |
| A career started from a save in which the Amulet was not delivered went looking for the heir, 82 decisions | The next part is the first one that the journal in the save does not prove done (`career.upcoming`) |
| Eight decisions at a gate with its lever on the other side; bandits who had not noticed her were not in her list | [AI-382](../AI-382/README.md) |
| Putting things in storage: one item for every two decisions, the inventory and then the deposit | [AI-386](../AI-386/README.md): one action stores all spare gear, and no container needs a test |
| Martin walked from Kvatch to Weynon Priory. First the map was not looked at in this part of the story. Then the game refused it, because a bear cub was near, and she walked all the 88,000 units | The map is used in every part. Whoever follows her comes along on it, however far behind (read in the game's code). Refused because of enemies, she walks on and looks again 4,000 units further, with nobody after her |
| `gather` went to twelve mushrooms that had been picked in the session before | The game marks a picked plant. In four sessions, all 175 plants had the mark after they were picked, and the 15 that had it before gave nothing. They are skipped now, and no longer in her list |
| Jauffre said "come along" and left the chapel by its door. The search led back to where the last save had him: 24 decisions until she found him in the house | [AI-383](../AI-383/README.md) |
| "Altar of the Nine", asked for in a chapel, and "Great Chapel of Stendarr" outside it: the names fitted several things, or none, so she was asked again, 4 decisions | [AI-380](../AI-380/README.md) |
| A conversation with someone in a chair, approached from behind it: the back of the chair was in the way, 2 decisions | Left alone: 3 of some 270 approaches to people |
| She claimed "done" five times, because each answer said `completed`. "Aim lower" was sent as a look up in half of all cases | [AI-384](../AI-384/README.md) |
| Cloud Ruler Temple: the map marker lies below the gate, and she counted as "there" with Martin still on the road | A place is more than its map marker, and the welcome is waited for |
| A sack for storage on the floor below, then behind a beam, 12 decisions. A stool, 9 decisions. A wall beside a door, twice | [AI-384](../AI-384/README.md) |
| `loot` with a name left the quest book on the body, because it leaves quest items alone | It takes what a quest is after, and the papers on a body |
| The saved journal was behind after every conversation about a quest: map, tab, quest, close, 4 decisions | `consult journal` opens the page in the game itself when the save is behind |
| Cured, sick again within the hour, and half across the country for a blessing the altar gives once a day | The time of the next blessing is kept, and the cure is not offered before then |
| The summary of a session listed a map marker and a warhammer among the diseases caught | Only what the game calls contracted, and vampirism |
| Baurus led the way through the sewers for minutes, and `follow` ended every 12 seconds. In older games 60 of 359 follows ended on a fade, some eight times in a row, because the game does not run between decisions | One request follows for a minute, waits out a fade, and gives a guide who stops eight seconds |
| Practising magic took 23 percent of the playing time in six sessions. Each cast waited 150 frames, the animation takes 111 to 120 (`cast_test_002`) | 115 frames, and longer once a press is lost |
| Given up on a bandit after ten seconds as "as fast as you". He strolled at under half her speed, and the way to him led round a bend | Only who goes at 60 percent of her pace or more keeps the distance |
| Two walks to a person in the Grey Mare ended at once on `locked_door`: another guest's room was before her, he stood a floor below. Of 111 such endings on record, 22 had a way that did not lead through that door | The door ends the walk only if the way leads through it |
| The ambush in the Sunken Sewer: her attack on Raven Camoran, at 2 of 75 health, was refused because he was "after someone else". That was Baurus, and he died. In all nine refusals that could be traced, the enemy was after a person on her side | She may attack an enemy that is after a person who is no enemy of hers, and her list says so (`reach.py`) |
| 30 decisions in the sewers under the Imperial City, at two doors behind walls | [AI-385](../AI-385/README.md) |
| `practice` said "no healing spell" to someone who knew two: the list had scrolled past its heading "Spells". 4 decisions | A row without a heading is a spell, and the click is repeated until the spell is selected (`care.py`) |
| The level-up screen: four decisions each time, though the plan for the level had settled the choice long before. All eight level-ups of the careers chose what the plan puts first | The screen is filled in without a question. Anything unusual on it is still hers to decide (`onward.py`) |
| Two locked shops in the Market District and a smith on the street who sold nothing, at ten in the evening, then the wait menu by hand: 8 decisions | A search now says when a shopkeeper sells again, and so does the locked door of the shop. It comes from their own schedule in the game's data: of 47 recorded talks it calls "shut", 46 had nothing for sale |
| `wait_hour` at full health and magicka passed no time. She stood at the tomb in Green Emperor Way at 11:06 to see it at noon: 4 decisions | The hour passes |
| Practising in Crumbling Mine was blocked by an enemy out of sight, and she walked back to Chorrol to practise there, with two of the bandits she had come for still in the mine. In all four recorded cases a blocked practice ended the visit | In such a place practice and its goals wait until it is cleared or left (`chores.py`, `tracker.py`) |
| "Countess Valga" led to the door of her bedroom, while Countess Arriana Valga stood in the same hall | Left alone: the only search of all sessions that missed a person this way |
| The persuasion wheel, one decision for each wedge. `shara_after_014` spent 23 on two people for "Canvas the Castle", and `015` another 19 | A free round is played out by the sizes of the wedges, and played again while it helps and a topic is out of reach. Bribes stay her choice (`onward._persuade`) |
| "Mountain Lions" was no longer marked, and she still took Quill-Weave's confession under another topic for the end of it | A topic whose answer moves a quest on now, by the game's own conditions, is marked `moves_quest`, and Goodbye names it. In 12 recorded talks with such a topic she had left it out twice (`dialogue_gates.moves_on`) |
| Orok went through the castle door as she spoke to him, and `ask` reported an empty greeting | `ask` says that he left, and she goes after him (`talk.ask`, `onward.py`) |
| She was asked what to do while someone was still telling a long story, 20 times | She hears them out |
| "Painting in Castle Chorrol West Tower" and "paint stains" found nothing, beside the "Unusual Painting" and the "Paint Stained Carpet". 50 of 925 searches came back empty | The search drops what follows "in", "near" or "deeper into", and at last goes by single words, for what is in the same room (`vision._by_word`) |
| The hidden painting behind crates: 9 decisions of looking and stepping aside until a gap gave a clear view | She looks from the other side here too: the path grid has a spot behind the crates. 13 of 644 walks ended without the thing in view |
| Caminalda stood before Arielle Jurard, 5 decisions | She looks from the other side when someone else is in the line (`skills._other_side`). 3 of some 380 walks to people |
| 53 looks at the journal in six sessions. In 35 of them a "Quest updated" line had just taken the quest's entry out of her sight, in 11 the entry was cut off after 300 letters | `last_read_quest` is the whole entry of the quest that moved last, as the journal has it now, with the findings still missing (`quest_log.standing`) |
| `onward_try_011` was paid by Norbert Lelles and left for a mine, without the pay Azzan still owed her | The same: the entry that sends her to Azzan was out of sight |
| A question for a talk with one possible answer, 60 times. She gave it 57 times and pressed Tab in vain three times | She gives it (`onward._only_answer`) |
| She looks up a person, a room or "path to X" by its whole name, and is then asked what to do. In 122 of 130 cases it was to go there: of several hits the one with exactly that name, and the room rather than a door to it | She goes there |
| Arrived at the person, she is asked again. 57 of 73 times she spoke to them, 6 times she went on following them | She asks them what there is to ask, unless they lead her, sleep, or were asked within three hours |
| A long list takes two drags for each page: the first goes three pages too far, the second comes back. 328 of 882 drags | Open. All scrolling is 2 percent of the playing time |
| The rented bed was never found again: the search listed eight beds, and hers was not marked. 17 decisions, and the recommendation set aside | A search for beds says whose each one is: rented to you, nobody's, your guild's or someone else's. Of 915 looks at beds the rule agrees with every crime mark but none it lacks (`world.bed_rights`) |
| With the Countess' own key she kept out of the castle's private rooms for 25 decisions: the game marks every locked door that is not hers as a crime, key or no key | The door says that she has the key and that opening it is no crime. A walk opens it by itself (`skills.key_held`) |
| Fort Wariel: the walk ended on the roof, 285 above the door. 14 decisions, and the fort given up | Outdoors a last leg steeper than 45 degrees costs its height, and a door is not reached from another level (`navgrid.climb`). Of 1,617 recorded walks 23 change. Fort Ash had the same roof |
| Orok gro-Ghoth "could not be reached", because four walks had ended at his locked door. He unlocked it and walked past her | Failures at a locked door count while it is shut and in the way. Someone out of sight has left, and is followed (`skills.given_up`) |
| "Mountain Lions" was marked as heard, so `onward_try_010` left out the one question that moved the quest on. Some 60 decisions | A quest step in a box of its own clears what was heard, like one on the screen's edge (`curiosity.py`) |
| She asked for the door to a house from inside it, to get out, and was led in again. In both games | The way ends outside (`onward._leads_back`) |
| An open door across the path: 13 decisions of pushing at it | A waypoint no route can do without is tried from another side first (`navgrid.other_side`) |
| Spoken lines took 33 of 176 minutes in seven sessions, nearly as much as all questions to the model (39) | She reads a line and clicks it away, which ends the voice as in any game. The cursor waits in the upper half of the screen, where no topic can be hit (`skills.advance_dialogue`). Seen live in `shara_after_018`: 2 seconds for each topic instead of 11 to 16 |
| Maelona's answer moved her quest on. The journal page was open with the new entry on it, and `consult journal` said that there was none yet. `shara_after_017` then went back and forth between two people who had nothing to add | The map opens on the page that was read last, and the tab of an open page is no button. That counted as a failure (`world_map.read_quests`). An entry longer than 319 letters is completed from the master file |
| After each such notice the next decision went into the journal | She reads the page by herself once nothing is going on, and has the entry in `last_read_quest` (`session._read_moved_quests`) |
| Five pieces mended by a smith for 33 gold, two clicks each. Nothing was below 70 percent, so the one action for it was not offered | With the smith's list open all that is cheap to mend counts (`chores.smith`) |
| Looking for herbs by hand: `consult alchemy` twice, `brew` twice for lack of ten leaves, and a question in whole sentences that found nothing. 7 decisions of `onward_try_012`. Of 26 `gather` requests that found nothing 17 named no other place: only plants of the space she stood in counted, and in Chorrol or a cave there are none | `gather` goes to the next ground by itself: out of the building or the town, by the map to the visited place nearest to it, and then on foot. From Chorrol the next Aloe Vera is 133,000 units off, and 18,000 from Anvil. With a batch of one healing plant in the pack any other will do (`life_01` had 22 Cairn Bolete Caps). `consult alchemy` names the places, and takes a whole question (`gather.py`, `world.plant_grounds`) |
| `gather "Aloe Vera Leaves"` never picked anything. The plant is called Aloe Vera | It goes by either name |
| `shara_after_018` walked from Anvil's harbor round the town, away from Gweden Farm for 88 seconds, and was stopped with half the way done | A trip also gets somewhere while less than ever is left of the planned way (`trip.stalled`) |
| After an answer she had come for, "Goodbye" was one more question to the model: about ten in six sessions | With nothing left to ask, and nobody selling anything, she says goodbye by herself (`onward._goodbye`). She did so 17 times out of 22. In the other five she had heard of something elsewhere, and that counts as new |
| `shara_after_018` found Velwyn Benirus asleep behind a locked door at four in the morning. She left the door alone, and took four decisions to wait until eight | A locked door between her and a person tells where that person spends the day, and until when (`their_day`). With the hours set she begins to wait by herself, as she did 29 times out of 29 |
| Asked while the controls were still locked after a talk, she answered with a short wait: three times in 80 decisions | Waited for without a question (`onward._locked`) |
| `life_01_016` stood below a balcony door of the smith in Skingrad, and was asked what to do | The next look names the other door, and she goes there by herself (`onward.py`) |
| `shara_after_018` had 64 of 100 spare weight and was sent to her storage four times, once from Anvil, though nothing was left to put in it. `stash` only said "unconfirmed". 60 decisions, and the run was stopped | The goal and `stash` say what is left to sell, and to whom. In a life after Kvatch the alchemy tools stay in the pack, and 50 spare weight is enough (`market.advice`, `preparation.packs`) |
| The same load, 25 weight of chainmail and 14 of weapons, was worth no trip as two piles | Kinds that nine in ten merchants of a trade buy together are one pile (`world.also_buy`). All 57 smiths take armor and weapons |
| She reached Sabine Laul at a quarter to eight in the evening, on Sabine's visit to the other smith. There was no Barter in the talk, and nothing said so | Who has goods and offers none says when their schedule has them sell again (`talk._off_duty`). Outside these hours 78 of 150 recorded talks had nothing for sale, so nothing is said before that (`world.serves_again`) |
| `life_01` came to the shield shop in the Imperial City with 404 gold: "you have the gold for a Steel Shield". It cost 174, more than a third of her purse, so it was not bought, and she was sent to the next smith | What a shop asked counts from then on, not the guess of 100. A missing piece may cost what the rest of the list leaves over: the hammers, the healing spell and 50 gold (`market.afford`) |
| A refugee spoke to `life_01` on the way to a gathering ground, and the ground was written off as out of reach | What comes up on the way says nothing about the way (`trip.CAME_UP`) |
| Seven sweeps on two steep slopes, in both games, with every plant out of reach | Then the same request goes on to the next ground (`gather._beyond_reach`) |
| `rejoin_path` on such a slope: "that node is on another floor", 470 below and 1,000 away | In the open country only a point above or below at more than 45 degrees is on another level (`navguide.rejoin_path`). It refused 5 times in 250 sessions |
| `onward_try` is 87 percent ready with 20 of 100 spare weight. Herbs and tools are 39 of the 80 to lose, and two clubs, a mace, two daggers and a light outfit another 45, which nothing would have put away | The last step before Kvatch packs away the practice gear too, after the herbs (`market.to_pack`) |
| In the battle for Castle Kvatch `shara_after_023` took off her steel three times to train on "a lone weak foe": a scamp, a clannfear and a Dremora. Enemies busy with Savlian's men are not marked hostile to her | No practice while someone else within 3,000 units has a weapon out (`chores.in_battle`). Of 127 recorded practice fights it stops nine |
| `ask` left Berich Inian twice without "Guard House Key", the one thing she had come for. Any topic with the word "house" in it was taken for a service. 6 decisions | A service goes by its whole name (`talk.is_service`). Of the game's topics this changes three, and only this one has an answer |
| The user asked why Shara keeps changing between chainmail and steel. Hits on steel train Heavy Armor, a major skill, so while only Strength is wanted she trained in light armor: seven pieces changed and changed back for each weak foe. At most five blows landed in any of the 17 recorded fights, and in ten of them the next rank was 10 to 37 hits away | The steel stays on unless eight hits could raise Heavy Armor (`chores.armor_rank_near`) |
| "Leave this enemy alone: it is far off", for a scamp that had just stopped her walk. The rule spares the last gains of a level, and refused two attacks in all sessions, both on an enemy that was after her | Only an enemy that has not noticed her is left alone, and none in a battle (`preparation._ends_the_level`) |
| In the passage under Kvatch she searched for "Castle Gatehouse", found nothing, and tried to climb the wrong ladder beside a fire: 15 decisions and 36 health. Both ladders of the passage lead to "Kvatch", the right one 3,700 units on. Half of 28 empty searches indoors were for a way on, like "doors deeper into Telepe" | An indoor search that finds nothing lists the ways out (`vision.ways_instead`) |
| `repair` said there was no hammer, with sixteen in the pack. It looked at eight screens of the list. Four volumes of the Commentaries and a dozen keys come first, and the hammers came into view on the last one | It scrolls until the list ends (`field_repair.open_hammer`) |
| The user saw Onward practice Restoration with magicka going down and no sign of a cast. The game draws it: hand and flash are in view 60 to 90 frames after the press and gone at 100 (`cast_test_002`), and the picture was taken after 116 | A practice cast is two steps, and the picture is of the cast (`chores._one_cast`) |
| `life_01` stood behind a post for 24 of 33 seconds while two weak bowmen stayed 600 to 1,300 units off. The duel hides from whoever shoots and waits for them to come round. In 27 such waits of two seconds and more an archer came twice; a caster did in nine of 38 | No waiting for archers (`duel.hide_ok`), and up to three weak bowmen are run down like a single one (`chores.weak_shooter`) |
| She crossed the map to a bandit lair behind a hard lock, with Security 27. Of 43 lairs it is the only one with a locked door to the open | A lair whose door she found locked is not named again for a month (`tracker.lair`) |
| In the Great Hall of Castle Kvatch `shara_after` stood behind a corner for 240 steps while Savlian Matius fought three Flame Atronachs and two Scamps alone. He went down, all five turned to her, and she left with 93 of 219 health | No hiding while somebody fights the same foes beside her, and she strikes the one he is on (`duel._shared`, from the combat target the shim reports) |
| On the way to Cloud Top `life_01` was offered "the 2 unpicked plants around you", 12 seconds. Both stood out of reach, and `gather` went on to the next ground by itself: the map to Kvatch, across the country | When none of the plants here can be reached it says where the next ones grow, and goes there when asked again (`gather.gather`) |
| `onward_try` was offered "Mend the Rusty Iron Dagger" four times and `repair` found nothing to mend each time. She carries two, at 8 and at 0 percent, and it looked for the only one of its name | Of two alike the better one is mended, and the better one is drawn. One with a sound copy beside it does not count as broken (`field_repair._row`, `loot.show`, `probe_saves.broken_gear`) |
| `life_01` opened the map for Cloud Top, clicked, and nothing opened. She then walked, with 170,000 units to go. An enemy was near, and the game's message stood behind "Autosaving...". In 67 clicks the map stayed as it was six times, each time for an enemy | A click that opens nothing is a refusal for an enemy, so she looks at the map again on the way (`world_map.travel`) |
| `shara_after` paid for a room in Anvil, chose "option 5, the one the innkeeper rents out", and was led to a stranger's locked door, three times. The search sorts other people's beds last, and did so after it had numbered them. So the number stood for another bed. The same in `life_01_016` and `onward_try_013`: 8 of 822 choices | The numbers are given after the sorting (`vision.survey`) |
| `onward_try` asked for "Cheydinhal". Two road signs of that name came first of eight hits, 60,000 units away, and she walked to one. Signs close by were marked as such, those from the master files were not. The same rule took any activator named like a place on the map for a sign, so the Shrine of Sanguine was "a road sign, nothing to do here" | Only the eight city names are signs, near or far, and they are left out while anything else bears the name (`world.is_road_sign`) |
| `onward_try` had 21 healing potions, needed eight more Alchemy gains for Intelligence, and carried 24 Viper's Bugloss Leaves, 23 Bergamot Seeds and 20 Fly Amanita Caps, none of which go together. It asked three innkeepers for food, two pieces each, gathered healing plants, called `brew` with nothing to brew and read the recipes: 14 of 88 decisions, no potion | What brews with the piles in her pack is bought, and gathered once her healing potions are done (`preparation.mates`). On that pack `gather` now names a field of 64 carrots by Weynon Priory. The goal says whether she carries a batch |
| `shara_after` cast her healing spell 70 times in the guild hall, was told "mp_full", and stopped without a gain. Her casts cost five magicka and four of it are back before the next one, so the last one counted as a lost press. "You don't have enough Magicka" counted as one too and made her wait longer between casts | A cast counts by the lowest magicka on the way, and the message is read (`chores._one_cast`) |
| `shara_after_028` asked Emfrid about Weatherleah and stood in her shop's menu instead. With nine topics each drag moved the list by one row, `ask` gave up after three, and the number it held for "Rumors" was the barter button by then. 6 decisions | The thumb goes as far as the row needs, as measured in 42 recorded drags (`v3.menu_of`). After a failed pick `ask` reads the list again, and a topic nobody asked is not marked as asked |
| `shara_after_029` went round the farm Weatherleah for 77 decisions, 31 units short of the spot "Legacy Lost" waits at | [AI-391](../AI-391/README.md) |
| `life_01_021` left the path network and ran over a cliff: 84 of 182 health | [AI-390](../AI-390/README.md) |
| After that fall `heal` cast once, the cast never happened, and it reported "no_gain": 3 decisions | Open. It could press again when the magicka did not drop |
| Guilbert's room was locked in the early morning. She waited at his door until nine | Open. His daily routine is known, and she could have met him in the taproom |
| `shara_after` died four times in the shrine of the Mythic Dawn, each time from a save without her gear | [AI-401](../AI-401/README.md) |
| `onward_try` stood behind a plank wall for 30 of 52 decisions | [AI-408](../AI-408/README.md) |
| It trained on a summoned skeleton that could not reach it | [AI-396](../AI-396/README.md) |
| It could not store two clubs, and went back and forth with 19 weight too much for some 55 decisions | [AI-404](../AI-404/README.md) |
| During the sermon of Mankar Camoran Shara waited a dozen times for five seconds | Open |
| Walks ended by an enemy 1,500 to 7,000 units off that had not come nearer | Open |
| `life_01` tried `brew`, `repair` or the map with an enemy near: 6 of the first 34 decisions of `life_01_025` | [AI-409](../AI-409/README.md) |
| Shara fled from the shrine and changed from her katana to an axe for each pursuer | [AI-410](../AI-410/README.md) |
| `onward_try_027` went for a potion and gave it up twice: the inventory did not let her close it, and the potion was further down the list. Seven decisions | Open |
| The world map did not open on the right spot at Weynon Priory (`pan_blocked`), once. `travel` was used instead | Open |
| `travel` to Felgageldt Cave took the map to the Waterfront of the Imperial City and went 27,000 units on from there, into deep water | Open |
| Seed-Neeus was asked twice to buy weapons. She does not deal in them | Open |
| `onward_try` read all seven pages of its pack to find what to store: 7 to 12 decisions each time | Open. Gone when storing works at the first try |
| `gather` goes for plants on the far side of a rock. About 38 of 388 walks to a plant, six seconds each | Open. The master file has the size of the rocks and not their shape |
