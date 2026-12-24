# AI-369: an enemy that cannot reach her held up a whole Kvatch run

**Status: FIXED, live check passed.**

- **Seen:** `shara_kv_01` (Kvatch run from the ready save, code `kvatch_shara_1`). Failed: stalled at 219 of 219 health.
- **What happened:** a Scamp on a ledge 700 to 900 units above threw a fireball now and then. She attacked it five times,
  up to 270 steps each, without a blow. The attacker list then sent her back to it: "confirm its death".
- **Cause:** the harness did not know whom an enemy is after, or whether it has a way to her. The game does.
- **Fix:**
  - The shim reports three facts from each enemy's combat controller: `after` (its target), `can_reach` (the game's own path
    test) and `maneuver` (what it is doing). DLL: `E:\ViblivionQA\shims\play_target_6efab74f`.
  - `src/vibqa/play/reach.py`: an enemy with no way to her for two seconds, or after someone else, is no part of a fight
    unless it is within 300 units. Travel, fights and choices pass it by. It counts again as soon as it has a way.
  - The attacker list lets such an enemy go. `tools/duel_audit.py` still counts it, under `unreachable`.
- **Live check:** `ledge_live_03` (values: `can_reach` 0 for the whole fight, `after` the player), `ledge_live_04` (let go
  within two seconds, attack refused in one step). In `shara_kv_a1` she walked on, and that Scamp died later in the run.
- **Also from the user, same run:** gear is mended in the field only below 90 percent. Practice repairs are gone.
