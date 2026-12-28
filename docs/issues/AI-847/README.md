# AI-847: The view goes level and back between things that lie together

Ticket #7. Classified as an **AI play issue** (the harness's hands), all characters.

## Measured
The same ten sessions as [AI-846](../AI-846/README.md):

- 296 times something was brought under the crosshair: 150 at the first look, 25 only after the slow sweep up and down (42 % of all aiming time). About half of those sweeps were for the two Will-o-the-Wisps of [AI-740](../AI-740/README.md).
- In 111 of 125 other cases with several looks, the look stopped at something else on the way and had to be resumed.
- 81 times two things were taken from about the same place, with 44 frames between them (median). In 50 of these the view went level in between.
- After each plant or loose thing came a fixed wait of 30 frames, though the game hands it over at once.

## Fix
- The first look goes to the middle of the thing without stopping on the way (`skills._aim`).
- The last steps to a thing that keeps still are walked with the view already on it (`skills._view_on`).
- Of the things in reach, the one with the smallest turn comes first (`skills.next_at_hand`, for looting and gathering).
- After a pickup, 8 frames, and the rest of the 30 only when nothing has arrived yet.

## Options not taken
- Setting the view through the shim (its `face` command): exact in one frame, but not an input a player has. An aim takes 9 frames (median), so there is little to gain.
- Leaving out the check that the crosshair stays on the thing: it caught 8 of about 590 cases, for 7 frames each.

## Verified 2026-12-27
Merged in PR #110 (`7521b702`). Gathering 12 plants again from saves of the careers, build 398:

| Save | In the career | Replay |
|---|---|---|
| `batch1_good_054_t04774` | 1,876 frames | 970 |
| `batch1_good_054_t09031` | 2,665 | 1,385 |
| `batch1_good_054_t09750` | 3,270 | 2,472 |
| `batch1_neutral_061_t00086` | 1,506 | 943 |

The walks are not exactly the same, so this shows the size of the gain and not an exact figure. Only plants were replayed; loot from bodies and containers uses the same aiming and is covered by tests (`tests/test_play_at_hand.py`, `tests/test_play_loot.py`).
