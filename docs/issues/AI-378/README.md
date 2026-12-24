# AI-378: nothing notices that she is going in circles

**Status: BUILT**, on branch `qa/ai-play-career`. Checked on recordings, not yet seen working in a live game.

- **Seen:** `shara_kv_rt2` made the same round trip through two doors 46 times ([AI-377](../AI-377/README.md)). The model
  gave a sensible reason each time. No check stopped the run or told the model that it had been here before.
- **Why it matters:** the cause of one loop is fixed. The next one will have another cause.

## The check

Every loop looks the same from outside: decisions go by and nothing is gained. `play/circles.py` counts the decisions
since the last gain. A gain is a kill, a place not seen before, more of a thing carried than ever before, a skill or
level, or a quest that moved on.

| Decisions without a gain | What happens |
|---|---|
| 45 | `stalled` tells her the number and what she kept doing, and to do something else |
| 100 | The session ends as stalled. The career goes on from a save made before the circle began |

## Replayed over the recorded sessions

| Session | Longest stretch | What it was |
|---|---|---|
| `shara_kv_rt2` | 376 and 106 | Two doors, and a scamp out of reach |
| `nat_01_x` | 87 | One door, with three bandits who came along each time |
| `shara_kv_tr3` | 72 | The closed gate in the Citadel hall |
| `nat_01_t` | 71 | Sorting a sack in the guild tower |
| `nat_01_zn` | 62 | A shield the smith did not list |
| `nat_01_i` | 54 | Between a shop and a cellar for hammers |
| `nat_01_c`, `nat_01_k` | 47 | Waiting on Baurus; going through menus |
| Kvatch runs that passed | 43 at most | No warning in any of them |
