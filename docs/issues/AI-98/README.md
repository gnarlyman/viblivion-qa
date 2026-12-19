# AI-98 · A clipped conversation topic could open Persuasion

_Formerly H-292._

**Harness / QA Runner. Fixed locally.** In `L5_terra_22` on build 135, decision 57 chose Rats after asking about Contract. The [topic list](before.png) ended at Prophet. The Rats tile's center was at (84.5, 448) in the service area underneath the list. Turn 424 physically clicked [Persuasion](persuasion.png). After retrying the driver left, spoke to the client without the necessary topic, then stopped at a basement crime warning. `L5_terra_22_t01102` still had stage 0.

The [reader](../../../src/vibqa/play/v3.py) checks the visible height of the topic scrollbar. Its track can be decorative even when the marker accepts drag input. [Selection](../../../src/vibqa/play/skills.py) scrolls before clicking, with an end-of-track retry if the short drag made no progress. Require the same visible conversation text, topic index and label, then select the new row. [Controls](../../../tests/test_play_menu_gear.py) failed before the change and now cover a changed speaker, label, index and missing interactive thumb.

Resumed from `L5_terra_22_t00412` at Azzan. In `L5_terra_26` decision 2 independently chose Rats. The first drag at turn 10 did not reveal it. The second at 11 [showed the topic](revealed.png). At turn 12 the click landed at (84, 400). The [quest notice](added.png) and watch agreed on stage 10 at turn 17. `L5_terra_26_t00045` (`92d8e7544a19`) retained stage 10, Armorer 13, 6/10 and 86 gold. No changes to game files.
