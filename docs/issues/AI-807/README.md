# AI-807: Her sword was struck out of her hand, and she fought with bare fists until she died

**Type:** AI Play / Fighting. **Status:** fixed by [#75](https://github.com/gnarlyman/viblivion-qa/pull/75). Shown in the game, except for picking the weapon up right after it was lost. Found on 2026-12-27 by the owner in `batch1_good_038` (Elara), where it was a death.

**Seen:** at turn 409 a blow knocked the sword Witsplinter (`0006B1C2`) out of her hand. It lay 85 units away as `FF002D6C`, and she walked past it at 33 units. She had five other weapons with her, among them a Steel Longsword and a Steel War Axe. She fought with her fists for 652 steps, until she died at turn 1061.

**Causes:**
1. At the start of both attacks that followed (turns 546 and 879) she did reach for another weapon. The game refused: "You cannot change weapons while attacking". Her shield was still up from thinking, and the code waited only for blows to end. It did not try again.
2. During a fight a weapon was drawn again only if the hand had not been empty at the start.
3. A weapon that left the hand was put down as broken.
4. Nobody looked for the weapon on the floor.
5. The advice was "weapon broke, open the inventory". That took her into the menu in the middle of a fight, and attacks were rated low.

**Fix, for every character and driver:**
- The change of weapon waits for the shield and for a stagger too.
- An empty hand draws a weapon at any time in a fight, with up to 4 tries, 3 seconds apart. A weapon of another skill is taken before fists.
- A weapon that was knocked away is known as such: what it is and where it lies. She picks it up and takes it in hand when no enemy is near, or at once if there is nothing else to draw.
- The model is told which weapon the next attack draws, and where the lost one lies.

**Shown in the game** (build 392), from saves of `batch1_good_038`:

| Session | From | Result |
|---|---|---|
| `disarm_a` | `_t00508`, empty hands | Drew the Steel Longsword at the first attack. Killed the Dremora Kynmarcher, with 284 health left. With fists it had been 185 |
| `disarm_b` | `_t00856`, empty hands | Found Witsplinter 782 units away, picked it up and took it in hand |

**Not seen in the game yet:** picking the weapon up right after it was knocked away, and the changed advice. Both have tests only. What was knocked away is not kept when a session starts from a save. The rule for loot finds the weapon then, as in `disarm_b`.

**Limit:** nobody can choose to fight with their fists. A character with Hand to Hand as a main skill is given a weapon too, as before.

**How often:** 2 times in 60 sessions of `batch1`. The other one (`batch1_neutral_037`, turn 3345) had a weapon again after 2 steps.

**Code:** `disarmed.py`, `duel.py`, `loot.py`, `immunity.py`, `chores.py`, `preparation.py`, `situation_v1/tracking.py`. **Test:** `test_play_disarmed.py`.
