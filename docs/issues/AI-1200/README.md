# A cave that killed the character is offered as "in Tamriel", and they walk back in

**Domain:** AI play, survey options and follow-up steps (`play/vision.py`, `play/onward.py`).

## What happened
`vanilla_new_evil` (Veyrala) died in Pillaged Mine in session 084, again in 085 and again in 086, each time on the way to the same mushroom (`00015E59`). Each plan said "avoid Pillaged Mine".

- The option read "Travel to Cairn Bolete in Tamriel, 1311 m away". The mushroom grows inside the mine (cell `00015E45`). "Tamriel" is where the first door on the way leads.
- The option carried no word of the deaths there. Only the planner was told.
- In 085 the second leg into the mine was no decision at all: the harness went on by itself ("on to Cairn Bolete").

## Fix
- `play/fell.py`: each survey row names the cave or house the thing lies in (`place`) and what killed the character there (`danger`), for the whole site with its lower halls, until they have outgrown it. The text comes from `career.deadly`, as for the planner. The choice already reads both fields.
- `onward`: after a mere look-up, a place with that note is for the model to choose. A walk chosen with the note goes on.

## Evidence
Real data of 086 offline: the mushroom now has `place: Pillaged Mine` and `danger: Pillaged Mine: died there 2 times, last with … Minotaur and 1 Ogre …`; a mushroom in Hackdirt Caverns has only its place. Tests: `tests/test_play_fell.py`, `tests/test_play_onward.py`.
