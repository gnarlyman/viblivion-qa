# AI-476: The game stands still while she thinks, so nobody comes

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`life_01_037`, decisions 243 to 253, The Siren's Deception. The journal sent it to The Flowing Bowl to meet the gang. It asked four people
there, waited 28 hours in four parts and read the guide. Then the two women stood beside it.

## Cause

The quest's script counts ten seconds from her arrival in the bar, and then puts the two women there. The game is paused while the model
thinks, and hours of waiting do not count. Everything it did there until then had taken about nine seconds of running game.

In the game data 39 of 343 quests count seconds, most of them between 5 and 15, and 24 of them ask which place she is in.

## Fix

Indoors, among people, in a place that the current journal entry of an open quest names: before she is asked what to do, 15 seconds of the
game pass, in three parts. Once for each entry, and one part more after hours of waiting. Not with an enemy near.

Live: `onward_try_045` waited three times for 5 seconds at Wawnet Inn (decisions 129 to 131), as the quest A Venerable Vintage needs.

`onward.py`. Tests: `tests/test_play_onward.py`.
