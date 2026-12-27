# AI-805: "You cannot kill it", with six bottles in the pack that were made for it

**Type:** AI Play / Fighting. **Status:** fixed (`9b6336da`, #74), seen in play. Found on 2026-12-27 in `batch1_knight_033`, `_034` and `_035` (Urzara), where it was three deaths in a row.

**Seen:** in The Painted World Rythe gave her six bottles of Turpentine. Each costs a Painted Troll 100 of its 275 health. The first troll came alone. The forecast said: "it heals 2 health a second and you deal about 4: you cannot kill it with what is in your hand. Go past it or leave". So she backed off, ran past it towards the dead thief, and had all six trolls at her heels. In `batch1_knight_035` she used all six bottles in the last fight, against six at once, and killed one.

**Causes:**
1. The forecast counts her blows and what the enemy heals, and not the poisons in her pack.
2. "You carry 6 Turpentine. Each costs it 100 health" was only in the picture that the planner gets. The model that picks the moves never read it.

**Fix, for every character and driver:** a bottle counts with each blow that lands, one every 3.4 seconds (608 fights of `batch1`). With several enemies the bottles are shared out, to the weakest first. A fight that was lost before does not count when she carries bottles enough to kill the enemy. For the first troll the forecast is now about 9 seconds. The bottles are named with each move that attacks this enemy.

**Code:** `prospects.py` (`takes`, `_each`, `_stood`), `poisons.py` (`supply`), `heels.py`, `moves.py` (`_vials`). **Test:** `test_play_prospects.py`.

**Seen after the fix:** `batch1_knight_037`, from the same save as `batch1_knight_036`. She met the trolls one at a time, killed all six, brought back the brush and completed A Brush with Death. She was healed to 288 of 288 after each fight; the lowest in between was 30.
