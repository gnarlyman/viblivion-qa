**AI Play Issue (harness).** In a fight a character runs against a shut door or gate for 45 s, and does it again on the next order.

- **Seen:** `vanilla_new_knight_057` steps 687-689 in the High Fane (three times 46 s in front of the stone door `00090AA4`, the enemy 960 away behind it), `batch1_knight_215` steps 423 and 426 (same door), `batch1_neutral_216` (45 s and 29 s at a gate, the enemy 1,000-2,300 away).
- **Cause:** `duel.py` counts the time she does not get on, and set it back to 0 whenever the enemy was more than 4 units nearer than *a moment ago*. One that paces behind a gate comes nearer with every turn, so the count never reached its limit (240 frames) and the fight ran until its time was up.
- **Fix:** the count starts again only when she moves, or when the enemy is nearer than it *has been* since she last moved.
- **Test:** `test_running_at_a_gate_ends_though_the_foe_behind_it_paces` ("timeout" with the old code, "stuck" after 4 s with the new one; an enemy that really comes nearer is still waited for).
- **Open:** running to and fro over 80 units in front of a door (057 step 670) still counts as getting on; one case in three days.
