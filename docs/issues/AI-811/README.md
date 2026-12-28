**Class:** AI play / harness issue. Not a game issue.

## What happened

Urzara (`batch1_knight_039`, build 393, turn 477) met a Clannfear with 180 health near Bleak Flats Cave, at full health (308/308), and chose `attack FF002D3C tactical`. She held the Staff of Storms (`000914B8`, 30 shock, area 15 ft) at it until she died:

| | |
| --- | --- |
| Staff shots fired | 0 (15 left) |
| Blade swings | 0 |
| Damage dealt | 0 |
| Health lost in all | 477.9, with 5 Restore Health potions drunk |
| Length | 2,506 frames, 264 staff steps (237 `staff_aim`, 27 `staff_run`) |

The session ended cleanly on her death. No crash.

## Cause

`src/vibqa/play/ranged.py`, `_shoot`: a shot needs `opp["d"] > 2 * SELF * staff.area`, with `SELF = 40.0`. For area 15 that is **1,200 units**. The Clannfear was 109 to 611 units away for the whole fight, so the rule was false on all 264 steps. On 197 of them the other conditions that can be read from the trace were met (the clear line of fire was not checked).

Nothing ends such a fight. `care.py` hands over to the blade only on `empty`, `no_effect`, `lost_sight` or `timeout`:

- `no_effect` needs 8 shots fired. None were.
- `lost_sight` needs 6 s without sight of the foe.
- `timeout` is 120 s.

`ranged.choose` takes a carried staff in a hard fight without looking at its area or the distance to the foe.

## How far it reaches

28 of the game's 69 damaging staffs need more than 611 units, the farthest this foe ever was:

| Area | Distance demanded | Staffs |
| --- | --- | --- |
| 10 ft | 800 | 20 |
| 15 ft | 1,200 | 6 |
| 30 ft | 2,400 | 2 |

The last row is beyond `SIGHT` (1,800), so those two, Hrormir's Icestaff among them, can never be fired at all.

AI-496 was tested with the Staff of Lightning, which has area 0. The test names in `tests/test_play_ranged.py` show no case for a staff with an area.

## Possible fix (not tried)

1. Choose a staff with an area only when there is room to use it.
2. Hand over to the blade when no shot was possible for a few seconds, or when health is lost without a shot fired. This is the part that kills her.
3. Check the safety distance against how far a blast really reaches.

## Evidence

- `E:\ViblivionQA\ai_sessions\batch1_knight_039`: `events.jsonl` turn 477, and the staff steps in `duel_trace.jsonl`.
- It is the only staff fight found in `events.jsonl` of the three `batch1_*` careers, so how often it happens is not known.

Related: AI-496.

## Seen again, in her next session

`batch1_knight_040` (the retry, build 393), a Black Bear and a Spriggan near The Sentinel. Both fights were fought with the same staff:

| Turn | Steps | Shots | Health lost |
| --- | --- | --- | --- |
| 6 | 264 | 0 | 140 |
| 10 (still going on when this was written) | 1,019 | 3 | 809, healed in between |

The three shots were fired at **1,208, 1,515 and 1,241** units, all just beyond the 1,200 the rule demands for area 15. Of the 1,283 steps with a distance, 42 were beyond 1,200 and 795 were under 300. No blade was drawn.

So it is not a single case: with this staff in the pack, every staff fight she has had went this way (3 of 3). The answer after turn 6 said "You are losing this fight ... the Spriggan lost 0% of its health", and the staff was taken again four turns later.

## Cause of the distance, settled in the source (2026-12-27)

The rule kept her out of her own blast. The game does that by itself: `MagicCaster::FindExplosionLOS` (`viblivion`, `src/Oblivion/Magic/MagicCaster.cpp`) skips the caster, and adds the player only when somebody else cast it. The radius is `area * fMagicUnitsPerFoot` (22), so area 15 reaches 330 units, not 600. PR #92 drops the distance and watches for bystanders in the blast instead. Read in the source, not yet tried in the game.
