# AI-849: A career halts at its next start once the mouse wheel was used

**AI Play** · found live on 2026-12-27, caused by AI-846 (PR #110)

**Seen:** `batch1_neutral_063` died. The three starts after it (`_064`, `_065`, `_066`) failed within seconds, and the career halted:

```
checkpoints.py, _verify_turn: ValueError: non-physical input in New Game turn history
```

**Cause:** the history of a character is checked for input that a player could not give. The check knows four verbs, and `mouse_wheel` was not one of them. Every career on the new shim would have halted at its next start.

**Why no test saw it:** the replays for AI-846 ran from older saves. None went on from a save made after a turn of the wheel.

**Lost:** nothing but time. The saves are sound.

**Fix:** the wheel counts as a player's input in the three places that read the compiled turns (`checkpoints`, `breadcrumb_audit`, `judge`). Test: `tests/test_play_long_list.py::test_a_turn_of_the_wheel_is_a_players_input`, which checks a turn that `skills.bring_up` really makes.

## Verified 2026-12-28
Merged in PR #112 (`0ec78a07`). The refused save `batch1_neutral_063_t03280` loads again, and `batch1_neutral_067` plays from it. `batch1_good` and `batch1_knight` were restarted before they could run into it.
