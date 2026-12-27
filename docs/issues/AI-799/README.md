# AI-799: No way out of the Dagon Shrine at Lake Arrius

**Type:** AI Play / Navigation. **Status:** fixed (`9b6336da`, #74), played. Found on 2026-12-27 in `batch1_good_026` to `batch1_good_029` (Elara, four stretches).

**Seen:** with the Mysterium Xarxes in the pack she went back and forth between the entrance hall, the living quarters and the tunnel behind them, until two sessions stalled. In the tunnel she stood 750 units from the handle that opens the way out.

**Causes:**
1. The entrance door `00022C69` locks itself as soon as somebody is inside (`MQ06AntechamberEntranceScript`, `lock 100`). She read "Needs a key", and the search for a way still led there.
2. The tunnel behind the living quarters has no paths. The paths of Lake Arrius Caverns begin behind the rock wall `0009087A`, which the handle `00007EA0` opens. For the search the door into the tunnel led nowhere. The game has 72 doors indoors that stand off the paths of their room.

**Fix, for every character and driver:**
- A door to another place that she found locked, and can neither pick nor open with a key, is left out of every way. This holds for 3 hours, twice as long each time she finds it locked again, and ends when the journal moves on or she gets the key. It is kept from one session to the next. Only indoors: the doors of a town open in the morning.
- From every door off the paths the real ground is searched once, and the way found becomes a part of the path grid. That joins 52 of the 72 doors. It takes 15 seconds, once per game file.
- Where only something that moves is in the way, it counts if its switch is known. The gate then stands on the new way like any other, so she pulls the handle first. Four such ways with an unknown wall or gate are left out.

**Played:**
- `shrine_lab_1` (from `batch1_good_028_t00402`): locked door seen, back through shrine and living quarters, out through the tunnel, in the open after 4,600 frames and in Cloud Ruler Temple after 5,100.
- `shrine_lab_2` (from the tunnel): in the open after 2,000 frames. In these two saves the rock wall stood open, for she had used the handle in `batch1_good_027`.
- `shrine_lab_3` (from `batch1_good_026_t16443`, wall still shut): turned the handle, walked out, and was in Cloud Ruler Temple after 4,300 frames.
- `batch1_good_030` (the real Elara): out of the shrine, and the Mysterium Xarxes is with Martin.

**Not solved:** 20 doors are still off the paths.

**Code:** `byways.py` (new), `levers.py` (`no_passage`, `_no_way`, `doors_off`), `session.py`. **Tests:** `tests/test_play_byways.py`.
