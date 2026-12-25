# AI-457: No room for loot, because of a mace of 43 and second copies

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`life_01_035` carried 253 of 260, `onward_try_038` 254 of 270. Loot leaves 20 free, so both left everything where it lay, rings too. Each
had a mace of 43 weight, worth 40 gold ("Burden of Arrogance", "Dremora Mace"). `life_01_035` had two Kvatch Cuirasses and two pairs of
Chainmail Gauntlets as well, `shara_after_054` two or three of nearly every light piece.

## Cause

- The best Blunt weapon is taken and never sold, because Blunt trains Strength. Its weight was not looked at. A Club weighs 8 and serves
  better: a weak weapon lands more blows.
- What she keeps was looked up by its kind. So all copies of it were kept.
- The 20 that loot leaves free also kept her from things that weigh next to nothing.

## Fix

- A weapon only for practice may weigh 20 at most. Heavier ones are neither taken nor kept, nor fetched from the storage.
- One of each piece is enough. The others are for sale, and the sale leaves the last one: it counts, and sets the amount.
- What weighs 1 or less always fits, as long as she can still walk after it.

Live: `onward_try_040`, decision 22. It sold the Dremora Mace of 43 weight in the Flowing Bowl.

`market.kept`, `market.unused`, `market.sell`, `loot._Pack.fits`, `loot.wanted`, `tracker._practice_arm`. Test: `tests/test_play_market.py`.
