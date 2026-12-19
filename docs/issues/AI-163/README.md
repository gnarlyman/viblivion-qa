# AI-163 · Healing a wound while backing away

_Formerly H-357._

**Harness / QA Runner · fixed locally.** On build 135, `L5_terra_68`, decisions 139–148, Terra backed away at 52 HP but retained all 88 magicka down to 3 HP. It finally opened the [magic menu](magic.png) then died. The existing safe healing action avoids stationary casts near hostiles.

The model can request `retreat` with `heal=true`. Require injury, a complete known spell list, an affordable self-only restorative spell and a matching selected spell ID. Check for an active hostile, sufficient MP and a wound at the moment of input. Back away normally and try at most one cast. No potion use, automatic repeat or idle wait. The action records both HP and MP. An attempted cast earns no healing credit.

`L5_terra_74` survived the farm without needing to retreat. In [Crumbling Mine](retreat.png), decision 59, physical turn 878 delivered both inputs during a closing menu. MP stayed at 88. The next potion restored 35 HP. The fade regression in `test_play_vision.py` failed before delaying the spell input until the first unlocked movement step. Controls cover stale selection, insufficient MP, unknown spell list, mixed effects, full health and ordinary retreat. `L5_terra_78` resumed at the mine but selected a different action and healed after the encounter.

Later in the same run the model attempted five moving heals while [retreating from ogres](ogres.png). The action results at decisions 135–137, 140 and 144 each show six HP restored, from 77.47 to 107.47 total. The final retreat covered 405 units with magicka 19.244 → 9.242. The last frame still shows an ogre in pursuit. The turn limit ended the attempt before the character escaped. This verifies mobile healing in combat. The immediate transition from a closing menu remains covered by the regression test alone.
