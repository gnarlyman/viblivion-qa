# AI-466: What an errand names does not count in shops, on bodies and at the mortar

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_058`, decisions 159 to 165. She went to The Main Ingredient for the Glow Dust Azura wants. The trade inside `ask` sold her
brews for 484 gold and bought practice ingredients. Glow Dust was on the recorded shelf, at 71 gold. Nothing in the reply said so, and at
decisions 202 and 232 she was at the shrine again without it.

## Cause

Automatic trading, looting, selling and brewing know quest items, better gear, healing and practice. None of them read the errand (AI-463).

## Fix

- The names of all things that can be carried are matched with the errand. One word counts only with a capital letter, the longest name
  wins, and a number before it is the amount. What she means to sell does not count.
- A merchant's shelves are searched once for each of them. She buys it up to half of her gold. Above that, the reply gives the price and the
  action that buys it. The reply always says whether they had it.
- She takes it when she finds it, does not sell it, and the mortar leaves the needed amount alone, unless the errand is about brewing.

`errands.py`, `market.py`, `loot.py`, `preparation.py`. Tests: `tests/test_play_errands.py`.
