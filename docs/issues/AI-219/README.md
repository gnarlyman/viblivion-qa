# AI-219 · Approach a high shelf from a connected aisle when the wall blocks the pick

_Formerly H-413._

**Harness / QA Runner, build 135.** At `L5_terra_121` decision 174 and later `L5_terra_126` decision 100 the driver requested Withershins (`00074912`). The harness returned `wrong_floor`. The local graph contains 20 points at one elevation. The book sits 186 units above the player's feet near a wall shelf. A direct approach stopped on the opposite face of the wall.

From `L5_terra_121_t01134` (`016effbd4ab2`), two scripted decisions surveyed Restoration and requested the live reference in each disposable check. No activation, borrowed progress, new saves or model cost. All three ended at the two-decision limit with clean process and sandbox counts.

| Check | Outcome |
| --- | --- |
| `L5_shelf413_control` | [Wrong floor](before.png), scenery `0000C432` at sequence 3 |
| `L5_shelf413_eye` | The item is within estimated reach from the eye. [Looking up](wall.png) still picked the wall. |
| `L5_shelf413_route` | After the wall blocked the pick, a connected floor path around it led to [the intended title](book.png) at sequence 41. The live target was `00074912`, form type 21, with no red warning. |

A direct look is allowed only for a nearby item with no remaining path to another floor or mapped landing. After an unsuccessful pick against static scenery, try one connected same-floor approach from the other side and retarget. The driver still chooses whether to open anything. Synthetic tests failed at the old height cutoff and cover blocked picks, out-of-reach height, disconnected alternatives and existing stairs.

### Same approach from a different earned save

`L5_terra_127` selected the book on its first decision from `L5_terra_126_t00946` (`45fd802fdb97`). The path was correct. It turned at `[-29,-78]`, about 85 units short of the opening at `[31,-18]`, and hit [the partition](corner.png). The successful earlier walk reached `[5,-36]` before turning. Keep the intermediate points of these detours until within 45 units, as for a path rejoined after a blockage. The last point still permits an ordinary approach to the item.

`L5_shelf413_retest` used the same save and a single scripted approach with no survey or activation. The [live pick at sequence 43](retest.png) matched `00074912`. The test ended at its one-decision limit and cleaned up. The regression test checks both positions and the final approach.

From that room-entry save, `L5_terra_128` independently chose the book, reached it on the first attempt and [read it](earned.png). `t00048` (`de4cedf2ac54`) confirms Restoration 30 → 31, nine → ten major gains and Willpower credit 7 → 8. Both reading counters rose from four to five. Inventory was unchanged. This copy had a clear pick. See [AI-220](../AI-220/README.md) for the independent red-book checks.
