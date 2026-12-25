# AI-456: Nobody told her what the guard wants to see

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_055`, decisions 1 to 34, A Brotherhood Betrayed. Gelebourne's Journal proves the murder. She had read it in Raynil's room and
left it there. Then she went to Carius twice and asked him of Raynil Dralas three times. He always gave the same answer. She was in the inn
with the journal once more in between, and left without it. In the end she put the quest off.

## Cause

- The menu said: "Disposition 73 meets the 70 this person needs for Raynil Dralas. Ask Raynil Dralas now." One answer of his does need 70.
  It belongs to the start of the quest, and at her stage the game never gets to it.
- What he has something new to say about is Gelebourne, to whoever carries the journal. The game data say so, and nobody had read that
  condition. 517 answers in the game depend on what the player carries.
- Nothing marked the journal as something she still lacks.

## Fix

- The answers of a person are gone through in the game's order, with the quests where they stand. A gate that is passed is not shown,
  neither in a talk nor on the persuasion screen, and is no reason to win anybody over.
- For an answer that takes a thing, the topic says which one: "It is not in your pack: get it, then ask this." With the thing in the pack
  the topic counts as new, and `ask` asks it again. What belongs to a quest she has not begun is not given away.
- A quest's thing on the list of what is near says "not in your pack" while that is so.

Live: `shara_after_057`, decisions 9 to 28. Told what was missing, she fetched the journal, and Carius accepted it.

`dialogue_gates.Gates.gated`, `Gates.shows`, `talk.ask`, `talk.opened`, `protocol.nearby_of`. Tests: `tests/test_play_dialogue_gates.py`,
`tests/test_play_talk.py`, `tests/test_play_attackers.py`.
