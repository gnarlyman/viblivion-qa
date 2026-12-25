# AI-470: She does not find the body that has the thing on it

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`onward_try_041`, the quest A Brush with Death. The journal told her to take the Brush of Truepaint from the thief's body. Between decisions
54 and 101 she asked eight times for "Painted Thief" and seven times for "Brush of Truepaint". "Thief" alone found the body at decision 101.
It is called Bosmer Thief.

## Cause

- A search by one word of the name stopped at things that are loaded around her. The body was a little too far away and was known only from
  the last save.
- "Dead", "body" and "corpse" were taken for parts of a name.
- The brush is in the thief's pack. The one brush placed in the world lies in a room without doors, and that one was the answer.

## Fix

- One fitting word also finds what is not loaded, up to 15,000 units away in the same place. Names with more fitting words come first, then
  the rarer word.
- "Thief's body", "Dead Thief" and the like ask for a dead one of that name.
- A thing that lies nowhere she can go and that nobody sells is answered with whoever has it on them: "has: Brush of Truepaint". A note says
  that taking it from the living is theft.

Asked again at the recorded moment, "Painted Thief", "thief's body", "Dead Thief", "Thief's corpse" and "Brush of Truepaint" all put the
Bosmer Thief first.

Live: `onward_try_043`, decisions 3 and 4. A survey for the brush answered "Has it on them, by the game data: Bosmer Thief", and she went to
the body at once. It lay where the data said.

`vision.py`, `shelves.py`. Tests: `tests/test_play_shelves.py`.
