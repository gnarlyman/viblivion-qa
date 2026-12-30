**AI Play Issue** (resolved by PR #241, `12781a0a`). **Not a game bug.**

**Seen:**
- `batch1_good_133` (Elara), The Shrine of the Crusader (`01001E1A`): repeatedly attacked `Skeleton Champion` `FF0082AA`/`FF0082A7` behind locked `lock_level=100` Iron Gates `01001E1F`/`01001E20`, and `closed_door` turn 5553 against `Dread Zombie FF0082AD` (`0009F955`, `our_hits=[]`) permanently wrote `regenerates: true` into `_careers/batch1_good/fight_memory.json`.
- `batch1_good_136`: `moves._no_lost_cause` stripped `attack` against Dread Zombies for 55 turns even when `hp_drop`/`same_blocked_route` disrupted sill jumps; `FightModel.assess` added `math.inf` from unreachable secondary foe `FF008323` to `total_cost`; `options.py` offered `activate_target` on the live hostile Dread Zombie.

**Fix (PR #241, `12781a0a`):**
- `levers.py`, `reach.py`, `chores.py`, `session.py`: ingest live interior `ft == 24` door locks in `observe_live`, bar foes behind live closed locked doors before stamping `was_beside`, prevent third-party HP loss from clearing `behind_bars`, fix stale `self.__dict__` `keyed_doors` accesses, and record locked doors in `chores.open_between`.
- `session.py`, `combat/model.py`, `rt_play/moves.py`, `situation_v1/options.py`: skip `fight_memory` / `_regenerates` on `closed_door`/`door_shut`/`blocked_view`/`no_way`/`refused` and zero-hit exchanges, drop bogus `regenerates` on NPCs/zero-regen `bestiary` creatures (and scrubbed `0009F955` from `_careers/batch1_good/fight_memory.json`), skip `reachable=False` secondary foes in `FightModel.assess` cost/elapsed accumulation, preserve `attack` in `_no_lost_cause` after disrupted moves, and omit `activate_target` on live hostile crosshair targets.

**Verified:** `batch1_good_133 mt=106/121` mark `01001E1F`/`01001E20` in `keyed_doors` and `FF0082AA`/`FF0082A7` `away='behind_a_gate'`, `hostile=0`; `1083` targeted pytest tests + `275` synced-`main` tests + `replay-gate` `32/32 + 4/4` pass.
