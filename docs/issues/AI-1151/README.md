**Classification:** AI Play / Harness Issue (`viblivion-qa`: the `attack` action, `quest_guide`). Not a game bug.

**Seen:** `batch1_knight_212` (Urzara), raw_incident #458, turns 333-336. They asked Andragil for training, took the test ("You put up your shield, and I hit you"), and said "Yes. I'm ready." One decision later the decision model chose `attack` on Andragil (style guarded). Three swings, two hits of 103 and 120, and Andragil was dead. The plan said "Block her blows without retaliating".

**Lasting harm:** Andragil is the only one who trains Block beyond 70, so Block Training is over for Urzara (stage 200). The save keeps this.

**Cause:** `listen` with `endure` bears blows without striking, but it has to be chosen. Andragil counts as hostile during the test, so a fight is offered, and nothing in the `attack` action knew that the open step of the quest forbids it. `endure` also only stood still and did not raise the shield.

**Game data:** `AndragilScript` starts the fight, stops it after 40 seconds and then speaks to her. Drawing a weapon does not end the test (that part of the script is commented out), so the guide's "Draw no weapon" was wrong. Kynareth's bear (Forest Guardian, 15 seconds, one blow fails it) is the same kind.

**Fix:**
- A step of the guide can name who is only to be borne (`bear`). `quest_guide.to_bear` answers it while that step is open.
- `attack` on such a one bears the blows, whichever mind chose the fight.
- `endure` holds the shield towards the one who strikes, if a shield is on.

**Open:** Helvius Cecia (Hand to Hand) wants to be hurt with bare fists and calls it off when a weapon is drawn. `attack` would still draw one.
