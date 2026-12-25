# AI-462: A thing that was handed over is asked for again

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_057`, decisions 79 to 104, A Brotherhood Betrayed. Erline took the Mundane Amulet to speak a word over it. From then on the
goal said that Erline wants to see it and that she does not carry it. The quest was finished three talks later, and the text stayed. At
decision 97 she searched for the amulet in Bruma.

## Cause

The reminder from AI-458 knows what a person has an answer for and what is in the pack. It did not know that the thing had been in the pack
before, nor that the quest was over.

## Fix

- A quest's thing cannot be sold or dropped. So one that she had and has no more was handed over. It is neither asked for in the goal nor
  marked in a talk.
- A quest that is over wants nothing more.

`sought.past`, `quest_log.over`, `Gates.shows`. Tests: `tests/test_play_sought.py`.
