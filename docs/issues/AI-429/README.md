# AI-429: A person who said "come tonight" was not asked again that night

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_033`, A Shadow Over Hackdirt. Jiv Hiriel answered on "Dar-Ma" that he could not talk there and that she should come to his house at
night. That moved the quest on. At night `ask` left the topic out, because he had answered it before.

## Fix

An answer that moved a quest does not count as heard, so the same topic is asked again the next time.

`curiosity.Memory._asked`. Test: `tests/test_play_talk.py`.
