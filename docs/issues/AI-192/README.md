# AI-192 · Use travel speed to catch a retreating opponent

_Formerly H-386._

**Harness / QA Runner · fixed locally.** Build 135, `L5_terra_107`. At decisions 126 and 129 both guarded and automatic attacks spent ten seconds chasing a Bandit Bowman, with zero swings each. The first gap grew from 406 to 653 units. The player lost 16.2 HP. The travel action held the Run key but the pursuit action did not.

For a confirmed hostile, living target beyond reach, a New Game character on land now uses the same Run modifier as travel during forward pursuit. Keep the prior speed while sneaking, swimming, turning, positioning up close or when Run is disabled. Guarding, strikes, magic and the decision to pursue are unchanged.

### Matched controls

Disposable mock sessions from `L5_terra_107_t02806` (`f199068bd5c1`). Same survey, travel option, protection attempt, skill notice dismissal and two guarded requests. The driver only delivered the dismissal when a menu permitted it. For `06` the process disabled `HOLD_RUN` inside `skills.attack` only. Both began the first pursuit on world frame 1686 at (88732.2891, −94314.8984, 47.2286) with 107.352 HP and 88 MP. The same opponent had 12 HP at (88426.94, −93986.54, 53.63).

| Session | Distance after first request | Swings across both | Final HP, player / opponent |
| --- | ---: | ---: | --- |
| [QA_pursuit_06 walking](walk.png) | 550 | 0 | 69.645 / 12 |
| [QA_pursuit_05 running](run.png) | 63 | 8 | 84.302 / 1.6 |

Both requests timed out in both sessions. No damage registered on the first two swings. A single matched pair shows the ability to close this gap. No win or survival rate can be inferred.

`QA_pursuit_01` encountered the [Light Armor notice](notice.png) instead of a full exchange. `02` walked and [made no contact](old.png). In `03` the notice appeared later and interrupted the first attack. In `04`, an intermediate version released Run at twice reach. It hovered around 250 units for several seconds before [closing to 146](intermediate.png) at timeout and killed the opponent on a second attempt. The unit controls at 406 and 247 initially failed. The updated pursuit, magic and v3 suites passed 161 checks. No controls earned checkpoints or campaign credit.
