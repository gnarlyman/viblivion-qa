# AI-440: Steep steps count as a fall

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

12 walks in 90 sessions ended with "You walked off a drop and fell". None of them cost health. In Bruma she was 6 to 11 units from the mapped
path (`shara_after_047`, decisions 31 and 90; `shara_after_048`, 113), and two guild houses have such stairs as well. Each time the place was
also noted as a ledge to keep away from. Only one was a real fall (`life_01_033`, 233, 1,502 units off the path).

## Cause

She runs down steep steps faster than she drops.

## Fix

After a fall the walk goes on when she is unhurt, in the same area, within 120 units of a mapped path, and no enemy is coming. At most three
times per walk. The note about the ledge is taken back.

`trip._Trip.land`. Test: `tests/test_play_trip.py`.
