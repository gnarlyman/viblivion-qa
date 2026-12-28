**Type:** AI Play Issue (`AI-*`), harness code, low priority. Not a game issue and not caused by build 393.
**Status:** open, cause confirmed in code. Found on 2026-12-27 in the career `batch1_good` (Elara), session `batch1_good_041`, build 393 (`qa-live-rc1`), quest A Brush with Death, The Painted World.

## Seen

She walked to the body of the Bosmer Thief (`0001BC2B`) for the Brush of Truepaint. The observation said `"dead": true` each time.

| Turn | Action | Result |
| --- | --- | --- |
| 164, 165 | `travel` arrived, then `ask 0001BC2B`, "asking Bosmer Thief" | `hostile_near`, no frames |
| 166 | `loot 0001BC2B` | `hostile_near`, no frames |
| 171, 172 | `travel` arrived, then `ask 0001BC2B` again | `hostile_near`, no frames |

Two Painted Trolls were on her. The game stood still for both asks, so they did not cost her the fight that she lost at turn 184. Without enemies near, `ask` would walk up and activate the body.

## Cause

`onward._to_ask` picks the person she has come to by type and name, and does not look at `dead`. The rule for `go_to` in the same file does (`not row.get("dead")`).

## Suggested fix

Leave out the dead in `_to_ask`. When the one she came to is a body, the next step is `loot`.

**Code:** `src/vibqa/play/onward.py` (`_to_ask`).
**Related:** [AI-470](../AI-470/README.md).

## Seen again, and no longer low priority

Veyra, `batch1_neutral_044` (build 393), same quest and same body, with one Painted Troll on her. From turn 116 to 141 she asked the dead thief **eight** times (116, 121, 126, 129, 132, 135, 138, 141), each `hostile_near`. Between the asks she surveyed for him and walked up to him again. Her health went from 136.6 to 77.0 in that time, and she died at turn 149.

She tried `loot` once (118). That is refused too while an enemy is near, so naming the right action is only half of it: the loop goes on because "arrived, then refused because of the enemy" does not count as a failed step.

Possible fix, besides leaving out the dead: when the action at the end of the way is refused for an enemy, do not offer the same way again until that enemy is dead or away.
