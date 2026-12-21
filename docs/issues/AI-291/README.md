# AI-291: finished jobs from an earlier branch kept being listed

- **Domain:** AI Play / jobs reference (`src/vibqa/play/opportunities.py`, `src/vibqa/play/quest_log.py`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** DeepSeek v15cp, `20261219_050912_1612`, turns 440-594 (build 135, goal `kvatch_gear`).

## What happened

DeepSeek spent about 150 turns going between Azzan in the Anvil Fighters Guild and `consult jobs`. Each time, the jobs reference listed The Siren's Deception as Anvil work. Its journal entry already said Maelona "paid me my gold as promised". Azzan only repeated old lines, and the model asked him again.

The jobs list skips titles in `session.completed_quests`. That list comes from the clean origin of a new game plus completions seen during this session. Work finished on an earlier node of the chain is not in it.

## Fix

- `quest_log._read_quest` now keeps the QSDT flags byte: an entry item with Complete Quest (`0x01`) set goes into `Quest.completes`.
- `quest_log.finished(master, saved, title)` is true when the latest saved entry for that one quest is such a stage.
- `opportunities.jobs` treats those jobs as completed. They are left out of the list and named under `already_finished`, with the note "do not ask again".
- A `consult journal` row with a completing entry carries `finished: true`.

## Verification

- Real `Oblivion.esm` plus the v15cp node save `20261219_050912_1612_t04063`: The Siren's Deception, The Unfortunate Shopkeeper and A Rat Problem are `finished`. Breaking the Siege of Kvatch and Legacy Lost are not. 246 of 343 quests have a completing stage.
- Test: `tests/test_play_jobs.py::test_a_job_finished_on_an_earlier_branch_is_not_offered_again`.
