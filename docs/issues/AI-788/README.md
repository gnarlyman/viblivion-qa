# AI-788: Jumped into the column of fire in the middle of an Oblivion tower

**Type:** AI Play / Navigation. **Status:** fixed in code and tests. Found on 2026-12-26 in `sw_r3_2_on0` (a test run from a save of Elara's climb), The Blood Feast.

**Seen:** at 240 of 240 health she looked for a way off a ledge, jumped down toward a floor 474 units below, and was dead 336 units farther down. Falls of 1,400 and 1,800 units had cost 114 and 146 health before.

**Cause:** in the middle of every Oblivion tower stands an invisible area, `TriggerAreaFireColumn`, 1 to 4 on top of each other. Its script (`OBTrapLavaColumn01SCRIPT`) casts `TRAPFireColumnDEATH` (10,000 damage) on whoever touches it. The area reaches 279 units from the middle. She meant to land 386 from the middle, but her run carried her on in the air, and at 248 she was dead. The search for ways over the ground (`footing`, `solid`) only knows what is solid.

**Fix, for every character:** areas whose script kills with a spell are read from the game data with their size: 69 in 23 rooms. The ground search takes them for solid. It walks round them, puts no goal in them, and takes no drop whose run would carry her into one.

**Checked:** on the real room the old search gives exactly the way she took. The new one takes a drop that stays 363 units from the middle.

**Again, in a fight:** `fall_lab_9` reached the Sigil Keep of The Blood Feast, where a smaller column stands. The last Dremora backed off toward it, she went after it, killed it, healed to 240 of 240, and what was left of her last lunge carried her in. 240 health gone in one step, 150 units from a middle with a radius of 128. Only the search for ways knew the area, and a fight does not look for one.

**Second fix, for every character:** each step is checked now, whoever asks for it (`deadly.py`), beside the checks for lava and edges. Keys that lead into such an area are left out. A walk may pass closely, because the game's own paths come as near as 19 units. A fight, a dodge and a retreat keep the room they need to stop in.

**Checked on recordings:** of 23,600 steps in such rooms (39 sessions) it changes eight: the last six before that death, and two sideways ones right beside the column.

**Played:** `fire_lab_1` to `_3`, the same fight from the save before it: nobody died. The guard spoke up twice, once and never.

**Tests:** `tests/test_play_solid.py`, `tests/test_play_pits.py`, `tests/test_play_magic.py`.
