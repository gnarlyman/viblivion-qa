# Characters stand still while the harness works things out

**Domain:** AI Play / harness (no game issue). **Seen by the user:** Mograsha walked into a room, stood there while a foe hit them, and died (`vanilla_new_knight_008`, turns 329 to 330: 889 frames, 15 s, without anybody at the controls).

## Measured
- The decision model is not the cause: 0.2 s a call, no error 429, no waits. Plans take about 10 s, the same for all.
- `before.gap_frames` is 20 to 33 % of the played time in old and new sessions alike (`batch1_knight_130`, `_150`, `_167`, `batch1_neutral_178`, `batch1_good_176`). Six games at once did not bring it, and it is no matter of the character's kind.
- What the main thread did meanwhile (stack samples of all six sessions, and labs `lab_carry29` to `32` with a profiler):

| Work | Cost | When |
| :-- | :-- | :-- |
| Nearest plant for each brew: every plant of the world against every way out | 2.5 s | after each door |
| Index of storage chests, first search for ways | 9 to 12 s | first look of each session, with the game running |
| What errands ask for, counted for each thing in each barrel | up to 1 s | each look round |
| Who carries which key, and which gates are shut, asked again for each door | up to 1 s | each search |
| Reading the whole recording back three times | 6 min 40 s | end of a session |

## Changed
- The search measures all ways out at once and asks exactly only for the likely ones: same answers (32 searches compared byte for byte), 2.6 s -> 1.4 s in a new place, 2.3 s -> 0.8 s after that.
- The chests and the first search for ways are done before the game starts.
- Errands, kinds of barrels, key carriers and shut gates are each looked up once.
- The session counts its summary along (0.03 ms a turn). Same summary as the one read back for five real sessions.

## Still open
- Pauses of 5 to 15 s on the first walk after fast travel and after a checkpoint, in long sessions only. A lab of the same trip has none.
- Each new spot still costs 0.2 to 0.6 s for the ways to the quest targets.
