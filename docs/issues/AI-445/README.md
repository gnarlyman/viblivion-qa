# AI-445: She has all the evidence, and is warned off the accusation

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_035`, decisions 10 to 75, Canvas the Castle. She had every clue against Chanel, asked "Accuse" and backed out five times. The answer
carried a warning: it may cost 30 disposition and move the quest to a worse stage. In the end she won Chanel over with persuasion (68 to
73), and Chanel confessed at decision 88.

## Cause

- The warning took the worst of all answers in the game, for any person and any stage. 30 is what accusing Orgnolf costs. Accusing Chanel
  costs 20, and only without evidence.
- The stage of a quest was read from its newest journal entry. An early entry that came late set it back, though the engine only ever
  raises it (`TESQuest::SetStageDone`).
- Nothing said what to do about the disposition of 70 that Chanel needs.

## Fix

- The answers to a topic are gone through in the game's order, for this person, this stage and this disposition, up to the first one that
  fits. Only what can be said now counts. On the real game data accusing Chanel at stage 60 costs nothing, and accusing Orgnolf costs 30 and
  moves the quest.
- The stage of a quest is the highest one recorded, also from what the screen has shown since the last save.
- Below the needed disposition the answer comes with advice: say something else for now, use Persuasion, ask again.
- No automatic goodbye while a choice of hers is open, nor after a persuasion she chose herself (AI-439).

`dialogue_gates.Reply`, `dialogue_gates.Gates.cost`, `quest_log.stages_now`, `curiosity.Memory.observe`, `onward._goodbye`. Tests:
`tests/test_play_dialogue_gates.py`, `tests/test_play_quest_log.py`, `tests/test_play_curiosity.py`.
