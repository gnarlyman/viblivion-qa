# AI-504: killed by Gable the Traitor, pinned by a Burden with 20 healing potions left

**AI Play / Fighting** · fixed in `src/vibqa/play/shed.py` (new), `duel.py`, `combat_magic.py`, `session.py`

## What happened

`onward_try_050` met Gable the Traitor (216 health, only silver hurts him) on the lower deck of the Emma May. She died after 98
seconds: 214 damage dealt, 520 health lost, 11 healing potions drunk, 20 left.

- Each of his hits adds 37 weight for half a minute and drains 3 health a second.
- She carried 253 of 280, so the first hit put her 11 over the limit. The game then allows no step and no power attack.
- In the 60 newest sessions 69 power attacks were ordered over the limit. None came: 66 became light blows and 3 nothing. She
  stood still on 77 of 100 looks, against 30 otherwise.

A second fault showed in the replays. She carried two brews named "Restore Fatigue", one of them with healing. The wrong one was
clicked, no health came, and one failed try ended all drinking for that fight.

## Fix

- **Weight:** when she is over the limit in a fight, she opens the inventory, which stops time, and drops the lightest thing
  that is enough. Nothing worn, nothing of a quest, no charged staff, and her best weapon only when the rest is not enough. If
  nothing would free her, she keeps it all.
- **Taking it back:** after the kill she waits up to 45 seconds for the Burden to end and picks it up again.
- **Potions:** two brews of one name are told apart by the number the list shows. One whose name no other potion shares goes
  first. Only three failed tries end the drinking.

## Checked in the game

The same fight from the same save (`onward_try_050_t04860`). The share is the fatigue below which she makes no power attack
(AI-507).

| Replays | Code | Won | Damage dealt | Health lost |
|---|---|---|---|---|
| `gable_c1` to `c3`, `gable_d1` to `d3` | before | 0 of 6 | 85 to 167 | 208 to 296 |
| `gable_f1` to `f3` | fixed, share 0.65 | 1 of 3 | 365 to 561 | 490 to 886 |
| `gable_g1` to `g3` | fixed, share 0.3 | 3 of 3 | 369 to 756 | 443 to 1,214 |

She put the Steel War Axe down in every one of them, and had it back after the wins. He heals himself with what he drains,
so more than his 216 health has to be dealt.

Tests: `tests/test_play_shed.py`, `tests/test_play_combat_magic.py`, `tests/test_duel_chase.py`.

## Still open

With one enemy she never leaves a fight that is going badly, although the ladder was 90 units away.

The last 98 health of `onward_try_050` went in one chain of staggers within 4.9 seconds: [AI-509](../AI-509/README.md).
