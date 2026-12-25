# AI-469: The survey does not say who sells a thing, or that it belongs to somebody

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_058`, decisions 211 to 254. She needed Glow Dust. The survey named four that lie about. One lies in the living quarters of the
Bruma Mages Guild. She took the map there twice and turned away both times: "permission to take it is unclear". At decision 256 she talked
with Selena Orania in the same guild, who trades in ingredients, about other things.

## Cause

A survey for a thing finds only where it was placed in the world. Whose it is was known to looting, not to the survey. Nothing knew what
merchants have on their shelves.

## Fix

- Each merchant's chest, what the merchant carries besides the clothes and weapons, and the leveled lists in both are read from the game
  data. A survey for a thing now begins with up to three merchants, the nearest first, and the chance that they have it at her level.
- What merchants carry counts only when they trade in such things. Otherwise one of them would sell the key of the own house.
- The lists are rolled as the engine does it (`TESLeveledList.cpp`): most of them leave out what is more than eight levels below hers.
- A thing of somebody else is marked as theft and stands last.
- The answer also says from which level on it is sold when nobody has it yet, which creatures carry it, and whether it grows.
- Setting out to such a merchant counts like an errand (AI-466): it is bought there.
- What she has had once for an errand is not bought again after she handed it over.

Compared with a shop seen, Ogier Georick's in `shara_after_058` at level 9:

- Glow Dust and a Daedra Heart lay on his shelf. By the data he always has one of each. He carries them himself, they are not in his chest,
  so a first version that read only the chests missed them.
- Troll fat, fire salts, imp gall, mort flesh, ectoplasm, boar meat and scales lay there too. By the data each has a chance of 70%.

She stood in his shop at decision 163, before the search in Bruma began at 211.

Live: `shara_after_060` (decision 21).

`shelves.py`, `vision.py`, `errands.py`. Tests: `tests/test_play_shelves.py`.
