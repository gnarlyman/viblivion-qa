# AI-553: A moral compass

**AI Play / Character** · works in tests, not yet seen in the game

The user: "Characters need a D&D style moral compass. An AI character is initially assigned a moral category and sticks to it. So good will defeat evil and
vice versa. If stealing results in that outcome, it's allowed."

Before, every character was told "never steal", whoever they were. That also blocked good deeds: the Cheydinhal Recommendation needs the Black Soul Gem from
Falcar's drawers, which belong to the guild's officers ([AI-495](../AI-495/README.md)).

**What it is.** One of the nine alignments, from Lawful Good to Chaotic Evil. It is chosen at the start (`--alignment`, or "Moral compass" on the start page;
`random` is possible), stored with every save, and cannot be changed later. A save from before counts as Lawful Good, because it was played under "never steal".

**Which side a quest is on** comes from the game's own data: a quest that raises fame serves good, one that raises infamy serves evil, some allow both.

| | Good | Neutral | Evil |
|---|---|---|---|
| Quests of the other side | refuses evil ones | refuses evil ones | takes them, prefers evil |
| Steals for a quest | only for one that serves good | for any she takes | for any she takes |
| Steals for gain | never | never | Neutral and Chaotic Evil |

Lawful characters steal only when the quest has no other way, and stay out of the Thieves Guild. Every theft is done crouched and only while the game's own
sneak eye says that nobody sees her.

**Open:** evil is only half there. Murder and attacks on peaceful people, which the Dark Brotherhood asks for, are not built.

Code: `play/alignment.py`, `play/quest_things.py`, `play/loot.py`. Tests: `tests/test_play_alignment.py`, `tests/test_play_quest_things.py`.
