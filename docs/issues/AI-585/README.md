# AI-585: the walkthrough had something useful for few quests

**Domain:** AI Play Issue. **Status:** all 249 quests have an entry. Eight of them are uncertain.

## Problem

The planner looks up `consult` / `guide`. The prose guides are searched by words. Only 17 of the game's quest
titles had a passage of their own. Other questions got the journal text, or an unrelated passage
("Manual of Spellcraft" found "Opportunities").

## What changed

- `src/vibqa/play/walkthroughs/quests/<line>.json`: one entry for each of the 249 quests, in our own words.
- `src/vibqa/play/quest_guide.py`: a title (or close to it) answers from the current journal stage on; a person,
  place or thing lists the entries that name it, open quests first; answers stay under 1,700 characters of JSON
  and say nothing unrelated.
- `session.py`, `guide` branch: asks the entries first, and drops a jobs passage that does not speak of the query.
- `tools/quest_dossier.py`: prints what the master says about a quest, to write an entry from.

## How it was checked

`tests/test_play_quest_guide.py`: titles, form ids, stages and names against `Oblivion.esm` (skipped without it),
answer size at every stage, stage-aware answers, no unrelated answer, the session's consult, no eight words in
a row shared with the game's own text. In use since `rt_life_07`, with every plan (AI-587).

## Filling another line

1. `python -m vibqa.play.quest_guide` lists quests with no entry.
2. `python tools/quest_dossier.py <editorID> [--talk] --out <scratch folder outside the repo>`.
3. Write `quests/<line>.json` in own words (the file format is in `quest_guide.py`). `at` holds real journal
   stages. `people`, `places`, `things` hold names exactly as the game shows them.
4. Add the line to `COMPLETE` in the test and run it.

## Still open

- Condensed or uncertain entries: Canvas the Castle, A Brotherhood Betrayed, Vampire Cure, Nothing You Can Possess,
  Gray Prince, Separated at Birth, Sins of the Father, Goblin Trouble.
- The 14 jobs of `jobs.json` are still a separate source.
- `reference_sources()` does not fingerprint the new quest files.
- `tools/quest_dossier.py` prints some actor values under wrong names ("FlameNode8" for Fame).
- Entries come from journal stages, scripts and dialogue conditions, not from playing. Check an entry that
  play contradicts.
