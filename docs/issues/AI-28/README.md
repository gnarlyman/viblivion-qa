# AI-28 — New Game load-menu history escapes validation

_Formerly H-217._

**Harness / QA Issue · QA Runner & Scripts**

Build 135, `5a9f1a0`. The New Game history check accepted checkpoints after a save was loaded. The recorded menu kind was `menu_1038`, which the existing saved-game selection check missed. This is a harness evidence issue. No game defect is claimed.

## Evidence

- `NG_crumb_01` raw turns 1602–1607. HP fell from 11.329 to 0.329. Turn 1603 recorded physical `top_menu=1038` and model `menu_1038`. Turn 1605 selected Quicksave, option 0. Turn 1607 selected Yes on “Are you sure you want to load this game?” The physical sample at 1606 already showed the loaded position and HP 52.756. Position before load was [5686.0103, 3138.7283, -424.9155], after load [4125.2026, 1309.4161, -485.3735]. [Confirmation](crumb-load.png)
- `NG_nav_full_01` raw turns 1283–1288. HP fell from 11.064 to 0.064. Turn 1284 recorded physical `top_menu=1038` and model `menu_1038`. Turn 1286 selected Quicksave, option 0. Turn 1288 selected Yes on the load confirmation. The physical sample at 1287 already showed the loaded position and HP 57.096. Position before load was [5790.5405, 2852.5994, -390.5324], after load [4009.2031, 1293.5417, -471.9115]. [Confirmation](nav-load.png)

Both captures show the confirmation over the save picker. The skill click can execute before the corresponding model action is journaled, so the physical position change appears one raw turn earlier than the model confirmation.

## Checkpoint impact

`NG_crumb_01` checkpoints from `t01702` onward and `NG_nav_full_01` checkpoints from `t01389` onward inherit the recorded load. Descendants inherit that history as well. Earlier checkpoints precede these observed loads.

No `top_menu=1038` or `menu_1038` was found in the sampled journals for `NG_full_03`, `NG_crumb_02`, `NG_crumb_03`, or their identified recovery descendants, including `20261215_093635_436e`. The latter two breadcrumb runs have independent recorded New Game roots. These negative controls cover recorded observations only.

## Fixed locally

New Game now ends the attempt when gameplay reaches the Load menu. The session records `load_menu`, retains failure context, skips the checkpoint write and yields to the existing recovery policy. The controller can resume only after cleanup, from a verified node, within the original limits. The menu by itself establishes an interruption. It does not prove death or a completed reload. An ordinary dialogue, a confirmation menu or positive fractional HP alone leaves the attempt active.

The exit judge flags the interruption even when the eventual outdoor samples are valid. The save-tree and breadcrumb audits independently refuse physical inputs from that menu, including skill clicks without a model-facing menu label. Regression controls failed before the change and passed afterward. They cover low HP, an ordinary message, a physical skill click, a later valid exit, a rejected vote and recovery from the latest usable save.

### Rechecking the original evidence

On the recorded traces, the judge now rejects `NG_crumb_01` despite exit turn 3551 and ten valid exterior samples. The breadcrumb audit rejects its first physical input on Load at sequence 1490. `NG_full_03` still passes. Save-tree verification rejects `NG_crumb_01_t01702` and `NG_nav_full_01_t01389` and accepts `NG_crumb_03_t03132` and `20261215_093635_436e_t01157`. [AI-27](../AI-27/README.md) uses these last two nodes.

The original batch and UI reviews are immutable historical evidence. The [replacement snapshot](NG_full_03_v2_audited.json) was recomputed from the original ten suggestions and the two eligible attempts. Its digest begins `a0cef1e3`. It has nine active suggestions and one retired retreat. [The original batch report](../AI-25/README.md#what-the-next-run-inherits) includes the recomputation command. The separate review directory preserves both analyses. A snapshot already distributed remains readable, so use the corrected file explicitly.

### The diagnostic title start

`NG_nav_full_01` ran with the old judge and the original 12-entry advice. It reached the [exterior after the reload](interrupted-exit.png) in 224 decisions at 110 HP, costing $3.452803. The original result says passed. The corrected judge specifically rejects turns 1284–1286 despite a verified physical exit on turn 2685 and ten valid outdoor samples. The breadcrumb audit refuses the input at sequence 1188. The [local passage check](../AI-27/verification.json) still independently establishes movement through the gate after the reload.
