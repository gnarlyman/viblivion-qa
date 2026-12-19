# AI-321: fight memory missed foes because of two ID forms

- **Domain:** AI Play Issue (`AI-*`), danger memory (`progress.py` `_remember_fight`, `session.py` `_compare_to_beaten`, `_load_fight_memory`).

## What happened

- `E:\ViblivionQA\ai_sessions\fight_memory.json` held the same kind twice, e.g. Timber Wolf as `0x0001E5F6` and `0001E5F6`, Zombie as `0x00025E6E` and `00025E6E`.
- The shim's raw `nearby[].base` is written `0x...`; `protocol.nearby_raw` gives the bare form. `_compare_to_beaten` looked up the raw form, so a kind saved bare from a fight's ledger was never recognized, and `beat_you_before` and the danger-cell notes did not fire.

## Fix (harness)

- `_remember_fight` and `_compare_to_beaten` key by `fmt_id(parse_hex_id(base))`. `_load_fight_memory` normalizes keys from older files.
- Test: `tests/test_play_care.py::test_a_remembered_foe_is_recognized_whichever_way_its_id_is_written`. Two fight-memory tests updated for the normalized key.

## Status

Harness fix in place; live check pending.
