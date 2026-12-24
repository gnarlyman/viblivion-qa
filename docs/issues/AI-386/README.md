# AI-386: putting something in storage took days and a decision per item

**Status: FIXED on 2026-12-24, live check open.**

## Seen

- A container had to pass a test before she could use it: leave one thing worth two gold at most, stay away for three days, come back
  and look. `shara_after` tried twice and could not even begin, because she carried only stacks. She was at 19 carry weight to spare.
- `life_01_016`, decisions 25 to 29: five decisions to put one pair of gauntlets into a sack that had passed long ago (go there, open
  it, close it, look up the ID, store).

## Cause

The test asked the game what its data already says. A container has a flag for "is filled again", and the harness only allowed
containers without it from the start, unowned or owned by a guild she belongs to. In all recorded games six containers were tested.
All six passed, and none ever lost a thing in up to 1,215 hours.

## Fix

- No test. A permitted container can be used at once, and tests that were still running end as passed when a save is loaded.
- A container from which something recorded is missing stays closed for storing, as before.
- `stash` with direction `deposit` and no item stores all spare gear in one action. Worn gear, the best and the practice piece of each
  kind, quest items and whatever is for sale stay in the pack.
- A trip to the storage is only suggested for gear that would be stored. Gear for sale used to count too.
- The goal "A tested storage container" is gone. The last step before Kvatch names the storage in use, or a hall of her guild.

## Checked

- Unit tests with the recorded menus (`tests/test_stash.py`, `tests/test_play_tracker.py`).
- **Open:** a live deposit without an item.
