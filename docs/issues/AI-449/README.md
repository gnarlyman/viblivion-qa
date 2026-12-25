# AI-449: The journal she was looking for was not on the list of things near her

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_051`, decisions 14 to 24. She went back to Raynil's room for "A Brotherhood Betrayed", stood in the doorway, 167 units from
Gelebourne's Journal, and looked around. The list of things near her named six people, four doors, a mug and a dagger. Mug and dagger
lay in the bar below. She searched for "Raynil's room" and a "Suspicious Note", found nothing and left for Anvil.

In the sessions 048 to 051 the journal was within 800 units and on her floor in 104 decisions. It was on the list in 27 of them.

## Cause

The list has twelve places. People and doors go first, on whatever floor, and things fill what is left by distance, counted flat. In a full
inn hardly any place is left.

## Fix

- What the game marks as a quest item is listed on top of the twelve when it is on her floor, three at most. A look round the room
  would show it to a player.
- Things on her own floor go before things on the floor above or below.

`protocol.nearby_of`. Test: `tests/test_play_attackers.py`.
