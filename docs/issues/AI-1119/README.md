# A quest without a marker is followed for ever

**Class:** AI play (harness). Seen in `batch1_neutral` (sessions 199-207), also `batch1_knight`, `vanilla_new_good`.

## What happens
A quest is left alone for a while after five vain visits to the place it points at. A quest that points at no
place is never counted. Veyra spent **1,523 decisions in nine sessions** on one step of "Taxonomy of Obsession"
(bring a living Gnarl to Mirili Ulven), and each plan began anew.

Measured on the 12 newest sessions of each of the six careers (72 sessions, 18,191 decisions):

| | decisions on one step of a quest |
|---|---|
| steps that moved on (318) | half within 12, 90 % within 91, 12 of 318 took more than 160 |
| "Taxonomy of Obsession" | 1,523, open |
| "Alteration Training" | 1,261, open |
| "Corruption and Conscience" | 684, open |

5,873 of the 18,191 decisions (32 %) came after the 160th on the same step.

## Fix
`quests/visits.py` counts the decisions for each quest until its journal moves. After 160 the quest rests for 24
game hours, then after each 50 more for twice as long. `quest_spots.silent` gives the reason, so the tracker,
the expedition and the refusal of plans (#419) all follow it. Nothing is counted behind a gate of Oblivion.

## Still open: leading a creature
The Gnarls do follow, also through doors. Nothing in the harness waits for a follower:
- walks end at each blow (`hp_drop`), or with `past_enemies` leave it 1,300-1,700 units behind;
- the next door is opened before it has arrived (207, steps 228-229, 327-328);
- the decision model kills the creature the plan wants alive (207, steps 148, 249, 352).

The original script takes the creature once it is within 768 units of her. Only this quest is known to need it,
so no code for it now.

**Merged:** #420 (518c79d1). Not seen in a live career yet.

**Seen live, 2026-12-31 (`batch1_neutral_208`):** "Taxonomy of Obsession" was put aside after 160 decisions. Veyra went to the Museum of Oddities and then on with "Understanding Madness" (turn 205).
