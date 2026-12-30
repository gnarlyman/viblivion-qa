# Duplicate character names chosen across concurrent new-game careers

**Classification:** AI Play Issue (Character Creation)

## Symptom
Fresh `new_game` career `vanilla_new_good_001` (`own_choice`, `neutral_good`) chose the name **`Elara`**, duplicating veteran `batch1_good` (`Elara`), and `vanilla_new_evil_001` chose **`Veyrala`**, a near-duplicate of veteran `batch1_neutral` (`Veyra`).

## Root Cause
`creation.Asked` (`src/vibqa/play/creation.py:121-143`) prompts `gpt-6.3-astra` (`low` effort) with `observation={"task": "Decide who the new character is."}` without passing names already used in `_careers/*`, and `creation.tidy()` (`creation.py:85-118`) performs no collision check.

## Fix Plan
- Collect taken names from `_careers/*/career.jsonl` (saved node `character_sheet.name`, save header fallback, and latest session `events.jsonl` `character_sheet.name` for in-progress tutorials before first save), excluding words explicitly mandated in `goal_text`.
- Pass `taken_names` to the prompt and reject exact or `>=5`-char prefix collisions in `tidy(..., taken=...)`, attaching a collision note on retry.
