# The steps of a walk count as decisions "in a circle" and end the session on the way out of it

**Class:** AI play (harness). Not a game issue.

`circles.Gains` ends a session as "stalled" after 100 decisions without a gain. The limit dates from the time when
every decision was the model's own. Now a walk to another town is one decision and about ten steps the harness
takes by itself (`onward`: look, go, open the door, look again), and all of them counted.

| Session | steps without a gain | her own | what she did at the end |
| :-- | :-- | :-- | :-- |
| `batch1_knight_213` | 100 | 56 | told at 45, left the matter, on the way to a new errand in another town |
| `batch1_good_210` | 99 | about 45 | told, left the city errands, had just arrived at the House of Mania |
| `batch1_knight_218` (Arena, a true loop) | 100 | 80 | same locked door |
| `batch1_neutral_196` (a true loop) | 100 | 95 | waits and surveys |

Measured over the last ~210 sessions of all six careers: 132 dry spells ended by themselves, 128 of them before the
80th step. So the limit is sound for decisions, only the counting was not.

**Cost:** the career goes back to the last save made before the circle (`career.py`, AI-378), so
minutes of play are lost for nothing.

**Fix:** she is told after 45 steps as before. The session ends after 100 decisions of her own, or after 200 steps of
any kind (a chain of the harness's own that never ends must end too).

**Other stalls of the last two days, by cause:** Arena door (AI-1166, AI-1180), lava way (AI-1186), trap door
(AI-1187), plank (AI-1185): fixed or logged.
