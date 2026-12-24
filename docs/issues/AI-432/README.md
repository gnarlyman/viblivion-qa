# AI-432: She won somebody's trust and said goodbye without the question it was for

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_047`, decisions 96 to 113. Arnora Auria would not speak of Jorundr to a stranger. Shara persuaded her from 47 to 64, where 60
is needed. Then the harness said goodbye, because the topic counted as answered, and Shara had to start the conversation again. The same
happened with Mels Maryon at the Shrine of Azura, decisions 235 to 244.

## Fix

A topic that someone held back counts as new once the persuasion has reached what the game data asks for. It is asked at once. `ask` does
the same. A free round that was enough is also the last one.

Live: `life_01_034`, decisions 73 and 74. Once Orgnolf liked her well enough, "Gather Clues" was asked by itself.

`talk.opened`, `onward._trusted`, `onward._persuade`. Tests: `tests/test_play_onward.py`.
