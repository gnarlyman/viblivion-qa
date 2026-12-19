# AI-235 · Scroll a clipped magic row into view before selecting it

_Formerly H-429._

**Harness / QA Runner, build 135.** From `L5_terra_131_t00730` (`cf3b0f9d8ed4`), Terra chose the first row of the magic menu in `L5_terra_133`. Its position overlapped the screen at y=5.2 px, but the list started at y=110.5 px. The [click missed](miss.png), returned `unconfirmed` and kept Heal Minor Wounds (`00000136`) selected. The character did not cast.

Use the magic list’s own track and draggable thumb for rows clipped at either end. Reuse the bounded list handling. Match the row index, label and cost again before a click and reject missing or changed rows. The old projection failed the scroll control. Tests exercise success, changed name, price and index, and a missing thumb.

`L5_power429_01` repeated the first five decisions from the same earned save without checkpoints. The [list began in the same position](before.png). The initial cursor sample differed. After three bounded drags, the exact spell appeared [on screen at y=127 px](selected.png). The selected ID changed to `00047ADD` and [remained selected after closing](closed.png). Both runs used the separate play shim. The scripted check exhausted its five decisions, removed its sandbox and left no game process. This checks selection only. No cast, campaign credit, Retail comparison or engine defect.
