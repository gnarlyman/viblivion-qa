# AI-628: Some rules hold for one creature or one place only

**AI Play** · fixed by AI-639 · asked for by the user on 2026-12-25

Rules must be general. A search of `play/` and `rt_play/` for form IDs in the code found none for a character, but these for single creatures and places:

| Where | What |
|---|---|
| `duel.py` `SUMMONERS` | only the Dremora Caitiff counts as somebody who summons |
| `duel.py` `EDGE_CELLS` | keeps away from edges in Reapers Sprawl only |
| `duel.py`, `navguide.crosses_shaft` | the open shaft of the Blood Feast |
| `engagement.py` | tactics for the first Kvatch gate: its doors, Scamps and Caitiffs |
| `navguide.SUMMON_S` | how long seven summoned creatures last, typed in instead of read from the game data |
| `navgrid.py` | about 28 hand-placed joins between paths |

**Decided by the user:** what is true of a place may be known to all. So the joins between paths and the rules for edges may stay. What is known of an enemy everybody knows (AI-639).

**Done:** the rules for single creatures are gone. Who summons whom, and for how long, is read from the game data (`bestiary.py`).
