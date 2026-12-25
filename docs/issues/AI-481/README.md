# AI-481: She asks somebody while crouching

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_038` had followed Quill-Weave crouching, and asked it while still down (decision 140). The game opened the pickpocket window. It
closed that without taking a thing, stood up and asked again. Shortly after that the game announced a bounty of 25 gold, and a guard stopped
it (decisions 149 and 150). 25 gold is `iCrimeGoldPickpocket`. Closing the window calls `PickpocketAlarm` when the roll against the victim
fails (`ContainerMenu.cpp`). `onward_try_010` (decision 258) and `shara_after_014` (314) had asked in the same way.

## Fix

`ask` stands up first. `talk.py`. Tests: `tests/test_play_talk.py`.
