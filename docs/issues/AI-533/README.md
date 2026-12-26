# AI-533: Up and down a well and in and out of a shop

**AI Play / rt-play planning** · fixed, checked in the game

In `rt_shara_03` she went to the well five times and to Borba's shop five times. Sonnet's plan was right: sell first, then fetch the ring. The
harness lost it:

- "Travel to Vidkun" counted as done when he was found in the data. The walk to him got stuck, and nobody noticed.
- "Loot" was meant for the body in the well. She had left, and carried it out in the shop.
- Later steps were offered beside the next one, so she went down the well before she had sold anything.
- Sonnet was not asked again for 42 decisions, while the decision model was 20 to 35% sure of its choices.

Fixed:
- A step is judged with everything that follows from it.
- A step for one place waits there. When she has left, the way back comes first.
- The step after the next is offered only when the next one has failed or cannot be done here.
- When the decision model is less than 35% sure, or gives "the plan no longer fits" 45% or more, Sonnet makes a new plan. Until it is
  there, 12 seconds at most, she does only what can be done on the spot. The game runs on.
- The next plan is made during the last step.

Checked in `rt_shara_05`: shop, well, ring, Deetsan, and on to the next quest, each once. In doubt she asked for a new plan three
times.

Tests: `tests/test_rt_play_life.py`.
