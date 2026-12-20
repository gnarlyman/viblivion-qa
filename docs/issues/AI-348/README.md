# AI-348: agents talked to people with the weapon drawn

- **Domain:** AI Play Issue (`AI-*`), skills (`skills.sheathe_if_peaceful`, `go_to`, `travel`).
- **Reported by:** the user: NPCs do not like a readied weapon in conversation; sheathe it when it is not needed and draw it again when it is.
- **Evidence:** in the last 40 sessions on 2026-12-19, 11 conversations were opened (activate → DialogMenu 1009). The weapon was drawn in all 11, e.g. `20261219_191454_77f1` t77. The only prompt was a hint when the crosshair was on a friendly person ("You can press ready to put it away"), which the models ignored.

## Fix (harness)

- `skills.sheathe_if_peaceful(session, ref=None)` presses the ready toggle only when:
  - the weapon is out (`body.weapon_out == 1`), so it is never pressed twice;
  - the game is in game mode;
  - no living hostile is within 1,500 units;
  - and either `ref` is a living, non-hostile NPC, or, with no `ref`, such a person is within 1,500 units.
- `go_to` arriving at a friendly person puts the weapon away first (`weapon_put_away` in the result).
- `travel` starting among friendly people (in a town, an inn or a shop) puts it away before walking. With nobody about, or with a foe near (a dungeon, the wilds), it stays drawn.
- `attack` already draws the weapon when it is put away (`skills.attack`), so drawing needs no new code.
- The conversation hint now says `go_to` a person does this and `attack` draws it again.
- Test: `tests/test_play_retreat_chase.py::test_weapon_is_put_away_among_friendly_people_only`.
