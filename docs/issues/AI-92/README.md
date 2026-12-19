# AI-92 · The alchemy picker offered an ingredient already in the recipe

_Formerly H-286._

**Harness / QA Runner. Fixed locally.** Build 135 `L5_terra_15` had already [added a cap](selected.png) when it attempted to add the same ingredient on decisions 113 and 114. The [dimmed row](grey.png) still accepted hover. The full-opacity item name had changed from 255 on turn 484 to 128 at turn 488. Flax Seeds remained at 255. Both clicks on the grey row were unconfirmed.

The [reader](../../../src/vibqa/play/v3.py) reports dimmed rows separately in the ingredient picker with the filter button. The repair list shares the menu number. [Tests](../../../tests/test_play_alchemy_menu.py) check the filter, normal rows and the original legacy menu.

| Build 135 | Evidence |
| --- | --- |
| Original `L5_terra_15` | Terra exited, checked the recipe, reopened alchemy and [succeeded](brew.png) on physical turn 515. `t00523` confirmed Alchemy 6 → 7. It [brewed again](second.png) at 551. `t00561` confirmed rank 8 and three Intelligence gains in total. |
| Revised `L5_terra_17` | Started at `L5_terra_15_t00476` and gathered an additional cap. On decision 14 the already selected cap appeared under `dimmed`. Terra selected Flax Seeds and [brewed](retest.png) on its first visit to the menu, physical turn 31. `t00039` confirmed rank 7. |

These are separate branches. They do not establish a completion rate. The number shown in the preview after creating a potion can be for the next brew. The first saved product on each branch had magnitude 3 and duration 10, even though the retest screen already showed 11.

### Same-session effects

Player creations previously acquired their effect profiles only at session load. Both new IDs initially had empty descriptions during the original session. Replaying the [signed changes](../../../src/vibqa/play/belongings.py) on turns 515 and 551 found one cap and one flax consumed each time with a new alchemy product. That can now request a quiet checkpoint even without a skill notice. The [session](../../../src/vibqa/play/session.py) checks for unrecognized player-made potions after saving. Reopening the actual saves successively resolved `FF000984` and `FF000985` to Restore Magicka with duration 10 and 11 respectively. [Inventory controls](../../../tests/test_play_belongings.py) and [checkpoint controls](../../../tests/test_play_checkpoints.py) check missing inputs, other item types, incomplete lists, failed saves and unnecessary rereads. The refresh was verified offline. The live runs predated that part of the change.
