# AI-484: What is missing for the next batch

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_045` had 11 Aloe Vera Leaves and 8 Lady's Mantle Leaves. The hint offered Alocasia Fruit and Ambrosia for the Aloe, the first
ones in the alphabet, and not the two leaves that were missing for ten healing potions.

## Fix

The hint begins with the pair in the pack that lacks the least: "Nearest to a batch: 11 Aloe Vera Leaves and 8 Lady's Mantle Leaves (Restore
Health). It takes 2 more Lady's Mantle Leaves."

`preparation.py` (`nearest_batch`), `chores.py`. Tests: `tests/test_play_chores.py`.
