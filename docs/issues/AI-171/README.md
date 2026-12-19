# AI-171 · Target small items among neighboring objects

_Formerly H-365._

**Harness / QA Runner · fixed locally.** Build 135, Skingrad Mages Guild Living Quarters. In `20261216_080944_3917` the approach to `00159879` at decisions 427, 431 and 440 kept missing Daughter of the Niben. The character looked at the [floor](floor.png) and [nearby objects](wrong.png). With just over 43 units of separation, a downward pitch of 44.2° targeted `0002D687`, a different book. Movement to the shelf did not prove that the book could be read.

Automatic recovery `20261216_091941_c4f9` started at `20261216_080944_3917_t06666` (`05a095a4f117`). The original approach still missed. Terra's next two looks [found the right book](target.png) at 42.47 units, 59.93° down and 4.15° left of the reference. It read and closed the volume. The [notice](notice.png) is corroborated by `t00090` (`925725d038e4`), Alteration 5 → 6.

The clean-start approach now spends three of its existing aim attempts probing the near face of a loose item at its own height. Horizontal spacing scales with distance. Keep the broad fallback and require the requested crosshair reference. No item name, room or asset ID enters the decision. The close book and miscellaneous-item controls in `tests/test_play_v3.py` missed before the change. A neighbor still cannot count as success.

`L5_terra_87`, same checkpoint, first decision. The [approach](approach.png) reached `00159879` in five aim steps. The original approach used eleven aim and twelve sweep steps without acquiring it. Terra [read the book](read.png), chose Exit and saved at `t00039` (`742f377901e7`). Alteration 5 → 6, 130 gold and six major gains. The arrival reported a fade, so no pre-read save was available to discovery.
