# AI-310: a disease cure search found nothing, and Haiku circled Anvil for 100 turns

- **Domain:** AI Play / survey (`src/vibqa/play/vision.py::survey`, `care.DISEASE_CURE`)
- **Status:** **Harness fix in place; live check pending.**
- **Seen in:** Haiku v17ck `20261219_115927_aea9`, build 323, t80-t187, with Wither, Helljoint and Witbane.

## What happened

- After the AI-308 refusal (Anvil's altars are destroyed) Haiku planned to cure with a potion or spell.
- `survey "potion merchant Cure Disease"` returned 0 hits; `survey "potion merchant"` listed Felen Relas and Wilbur, whom it had already bartered with. It went back to the desecrated chapel to look for a priest, waited, visited the Mages Guild and a house, and surveyed again.

## Fix

- Any survey whose query contains "cure disease" is read as `spell merchant cure disease`, which searches the spell merchants' spell lists by name, school and effect (`world.service_info`).
- `care.DISEASE_CURE` and the destroyed-altar hint name that query, and say a potion counts only if a Barter list shows one.

## Follow-up (v17cl, `20261219_122104_1210`)

- The query now worked (t478: Tumindil, Orag gra-Bargol and Uravasa Othrelas sell Cure Disease), but the spell needs Restoration 75. Haiku instead waited hours in the desecrated chapel for its priest Trevaia (`survey "living Trevaia"` empty, t455-t593); Knights of the Nine's NDPilgrim disables the chapel's living priests along with destroying the altars.
- A cure-disease survey now adds `cure_note` when the spell's minimum skill is above the player's Restoration (last save), pointing to another town's chapel altar. Any survey inside a chapel with destroyed altars adds `destroyed_note`, which now says the priests were killed and waiting does not bring them back.

## Follow-up 2 (v17cm, `20261219_123331_f72d`)

- The cure note worked: Haiku travelled to Skingrad's Great Chapel of Julianos (t86). There it activated the side Altars of Julianos, Akatosh and Arkay ten times (t508-t606); each answered "Make a pilgrimage to a Wayshrine of …". The Altar of the Nine (`00027DBE`, base `00064DAD` "CathedralAltar01"), the one that cured on 12-18 (`20261218_170516_83a8` t1186), stands at the far end of the nave and never entered its `nearby` list.
- `care.annotate_altar`: a side-altar pilgrimage message now carries a `note` that it does not cure and that the Altar of the Nine does (`survey "Altar of the Nine"`).

## Verification

- `tests/test_play_world.py::test_spell_merchant_matches_spells_and_schools_without_claiming_stock` (new assertion); `tests/test_play_care.py::test_a_cure_disease_spell_beyond_the_players_restoration_points_to_a_chapel`. `tests/test_play_care.py::test_a_side_altar_message_points_to_the_altar_of_the_nine`. Live check passed: Haiku v17cn (`20261219_124451_c08e`, build 323) went to `00027DBE` (t70), activated it (t71-t73, "afflictions banished"), and from t75 no disease was listed; max HP rose 134 to 154.
