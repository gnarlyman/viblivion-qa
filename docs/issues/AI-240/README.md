# AI-240 · Distinguish a learned power from one still recharging at the save

_Formerly H-435._

**Harness / QA Runner, build 135.** After [Orok’s statement](../AI-237/README.md), `L5_terra_135` offered Voice of the Emperor to other witnesses. At decisions 24 and 65 the model requested it. Both attempts stopped on aim checks. Neither is evidence that a second cast occurred.

The first ten earned saves starting at `L5_terra_135_t00063` all contained power `00047ADD` in the player’s cast list. Its remaining timer fell from 2875.50 at `t00063` to 2858.15 at `t00150`. No such list was detected in 123 earlier checkpoints across `L5_terra_128` through `132`, including the exact parent `132_t00764`.

Use a single validated actor block with nonempty, distinct references and positive timers on the supported save layout. Treat missing or ambiguous records as unknown. Show a recharge flag only on a matching learned greater power in spell queries. Prefer another safe Charm when present and remove the suggested action when only a spent power remains. The last save can become stale. The hint does not claim a live countdown, force a wait or disable a manual attempt after time passes.

`tests/test_play_advancement.py` and `tests/test_play_care.py` failed before implementation. They cover a pair of powers, truncation, ambiguity, invalid timers and references, changed layouts, other spells and fresh branches. No game defect claimed.
