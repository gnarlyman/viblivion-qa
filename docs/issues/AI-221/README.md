# AI-221 · Show when an incidental major gain can close the level and where later ranks count

_Formerly H-415._

**Harness / QA Runner, build 135.** In `L5_terra_125` and `127` a long walk raised Athletics 35 → 36 and closed the level with Willpower still at seven. Terra kept looking for a skill book or spell use to improve the pending bonus. At `125` decisions 151–154 both the attribute query and the guide failed to settle whether another rank would help. The HUD alone cannot establish where a gain counted.

### Checkpoint controls

* `L5_terra_127_t00890` (`81af05aaec4`) had ten major gains and two saved Willpower counts of 0 and 7. The disposable `L5_roll415_01` selected Protect from the spell menu and cast it once. [Alteration advanced](alteration.png) from 9 to 10. `t00009` (`f193fb34be2`) records 1 and 7. The pending bonus still projects +3.
* From `L5_terra_128_t00116`, the [campaign control](../../reports/main_quest/level3_menu.png) went straight to sleep with 0 and 8. Willpower rose 35 → 39. The resulting level 3 save had zero Willpower gains.
* From the same pre-sleep save, `L5_roll415_bed` inserted one Protect cast. `t00008` (`77dfba084de`) had Alteration 10 and counts of 1 and 8. The [same three selections](level.png) gave the same base attributes. `t00025` (`6141a518312`) was level 3 with one Willpower gain left over. Both scripted controls ended with clean game and sandbox counts. The short controls did not attempt level 5 or contribute campaign progress. No Retail comparison yet.

### Feedback

With one major slot and a single missing gain, flag other close major skills at 80% or more and the projected shortfall if one advances first. Flag travel when Athletics competes. Rebuilding the observations from `125_t01692` and `127_t00680` gives Athletics 99% and 96% respectively, Blade 81% and Willpower +3 at risk in both. A major that could close the gap stays in the [positive forecast](../AI-218/README.md). The estimates impose no travel restrictions.

With exactly ten major gains and two complete, valid rows, show later skill gains separately and explain any selected bonus below +4. Other queue shapes remain unprojected. Final credit still requires a verified save after the level-up. Both new tests failed before the change. The focused tests cover different plans, corrupted rows, progress below the reporting threshold, completed targets and a spare major slot.
