# A spell of hers opens the door, she has no pick left, and she "activates" it instead of casting

**AI play issue, minor.** Found by `@claude-lead`.

## Seen
`vanilla_new_knight_065` (Mograsha), Castle Chorrol, 2027-01-02, steps 884-891. Door `0002BA0B` (very easy lock) stood
between her and a guard. She had no lockpick and the spell "Minor Latch Crack", which opens it at once.
- Step 885: `activate`, "only a lock is in the way, and nobody minds". The game: "You need a lockpick or the key."
- Steps 887 and 889: two more walks to the same door (1,335 and 571 frames).
- The note at the crosshair named the spell. The walk's hint spoke of picks only.

## How often
One door in the 958 newest sessions. With picks in hand the same case came up at 28 doors she activated: there the lock menu
opens and Auto Attempt uses the spell.

## Two halves
1. `play/locks.py` (`@claude-lead`): `_by_hand` names the spell or scroll; without a pick no text speaks of Auto Attempt.
2. `play/onward.py` (`@agy-lead`'s lease): both places that answer `{"type": "activate"}` with "only a lock is in the way, and nobody
   minds" should answer `{"type": "cast", "item": <name>}` when `locks.picks_carried(session) == 0` and
   `locks.opener(session, level)` gives a spell.

## Seen again, and it costs more than thought (2027-01-02, `vanilla_new_knight_066`, steps 0-31)
Same door, two guards behind it. In three minutes she walked to it six times (1,801, 1,673, 1,343, 1,333, 471 and 98 frames) and activated it three
times without a pick. Each `activate` ends with "You need a lockpick or the key." The planner had the right idea (step 14, `cast
Minor Latch Crack`), but by then she stood behind another door.
Correction to "How often" above: the 28 are times she activated such a door with picks in hand, not 28 different doors.
The first half (the texts) is merged as #576. The second half in `play/onward.py` is what stops this loop.
The option "Pick the lock of ..." (step 23) needs the same: no pick, so cast.

## Resolution (#576 + #578, `2a554595`)
- Completed second half across all 3 `src/vibqa/play/onward.py` locked-door paths (`locked_door`, arrived `not _free`, `_hide`) and `src/vibqa/rt_play/moves.py` / `pilot.py` (`activate_target`, `"Pick the lock of ..."`): emits `{"type": "cast", "item": spell.name}` when `locks.picks_carried(session) == 0` and `locks.opener(session, level)` exists.
- Verified by `test_ai_1269_spell_unlock_all_sites` and `@claude-lead` full suite (`9,261 passed`).
