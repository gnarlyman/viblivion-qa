# AI-301: the agent did not know what effects were on it (Porphyric Hemophilia → vampire)

- **Domain:** AI Play / senses (`src/vibqa/play/care.py::conditions`, `care.vampirism`, `session.py` visible state)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** DeepSeek `20261218_171711_b473`. Porphyric Hemophilia (`0003DB3D`, SPEL disease, Drain Fatigue 5) first appeared at t922. Vampirism followed in later runs.

## What happened

- The shim reported the disease in `possessions.effects`, with a `spell_id`. The model only saw it if it chose `consult effects`, and even then nothing said it was a disease or what it leads to. DeepSeek never cured it and became a vampire.
- The vampire guidance said little about feeding, why the stage matters, or the cure.

## Fix

- New `care.conditions(obs, catalog)`, shown every turn as `conditions`:
  - `on_you`: active effects grouped by source spell or potion, with `kind` (disease, poison, ability, spell, potion, power, effect). Diseases come first.
  - `diseases` and `cure`: a disease does not wear off; cure it with Cure Disease, or pray at a chapel altar or wayside shrine.
  - `warning` for Porphyric Hemophilia: it turns into Vampirism after about three days unless cured.
- `vampirism` now says: vampires feed on people; each day without feeding raises the stage; at the highest stage most people refuse to talk and guards may attack on sight; feeding is a crime if seen; and the cure is a quest through a Mages Guild member, leading to Raminus Polus at the Arcane University. Staying a vampire is allowed.
- `driver_clean.txt` explains `conditions`.

## Verification

- On the real t922 observation and `Oblivion.esm`: `on_you` leads with `Porphyric Hemophilia / disease / Drain Fatigue 5`, followed by the Protect spell and the Warrior Birthsign, and it carries the warning.
- `tests/test_play_care.py::test_conditions_list_sources_and_call_out_a_disease_that_becomes_vampirism`. Full suite: 2653 passed; ruff clean.
