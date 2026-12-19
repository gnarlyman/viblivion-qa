# AI-91 · Carried items beyond the inventory window were unreachable

_Formerly H-285._

**Harness / QA Runner. Fixed locally.** At decision 20 of `L5_terra_15` the inventory query found three hammers. The [Miscellaneous tab](before.png) showed Books and a hint of Keys, with no control to reach the rows farther down. There was no Repair Hammer tile in the observation at physical turn 43.

The [inventory reader](../../../src/vibqa/play/v3.py) adds scroll options when the menu has a visible, draggable marker with track remaining. It can mention sections sampled below the viewport. The [selection handler](../../../src/vibqa/play/skills.py) drags the marker once and checks its new position. It never selects an item as part of that drag. Rows behind the tabs and above the pane are excluded while scrolling. In the personal repair list, the visible supply count and condition column have explicit fields. [Tests](../../../tests/test_play_menu_gear.py) include clipped rows, unchanged lists, hidden condition and count, missing drag targets and an attempted drop on the scrollbar.

### Isolated control

From `L5_terra_15_t00028` (`8abd9bc1906f`), `L5_pack_01` opened inventory, switched to Miscellaneous, scrolled four times and [reached the item](pack.png). Selecting it opened Repair. A single click on Iron Boots raised the displayed condition from [85](worn.png) to [95](improved.png). Three hammers remained. Verified the typed fields by replaying turn 12 through the final parser. This externally controlled check ended after ten decisions, no model spend and no campaign credit. Its sandbox was removed.

### Autonomous retest

From the same earned checkpoint `L5_terra_16` first stopped a scroll too soon. Later versions of the reader preview a few names below the pane. This first run reopened its pack, scrolled farther and used its own supplies.

| Earned save | Armorer | Endurance gains | Major gains | Gold |
| --- | ---: | ---: | ---: | ---: |
| `L5_terra_15_t00028` | 10 | 2 | 5 | 145 |
| [First increase](earned.png) at `L5_terra_16_t00055` (`4ad72a42de3f`) | 11 | 3 | 5 | 145 |
| [Second increase](second-rank.png) at `L5_terra_16_t00286` (`e1acfceee15b`) | 12 | 4 | 5 | 107 |

Over the two saves the driver used three hammers and bought two more for 38 gold. The [last screen](empty.png) had two hammers left and no eligible repairs listed. No level was gained. The resulting projection for Endurance remained +2.
