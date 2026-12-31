# Weapon rating ignores ENCH per-strike cost and magic magnitude; hits_ghosts and recharge split-brain on 0 < charge < cost

**Classification:** AI Play Issue (`viblivion-qa`). Follow-up to `AI-1034` (`4de4fc61`).

## Root Cause
1. `state/catalog.py:257-258` and `vib_sdl2_shim.cpp` expose `max_charge` / `charge` but **never** `WEAP.ENAM -> ENCH.ENIT` per-strike `enchant_cost` or damaging effect magnitude (only `staffs.py:48-65` reads `ENIT` for staves).
2. `ui/inventory.py:56-73` (`value_for_me`) prorates a flat `+50%` magic bonus linearly by `charge / max_charge`, crediting phantom magic damage when `0 < charge < enchant_cost` (**0 strikes left**), under-valuing mid-charge weapons with many strikes left, and ignoring actual enchant damage.
3. `ui/inventory.py:140-143` (`hits_ghosts`) and `combat/model.py:69-77` (`weapon_readiness`) check `charge > 0` / `charge == 0` instead of `strikes_left >= 1` (`charge >= enchant_cost`), so depleted `Mehrunes Razor` (`101 / 8000`, cost `163`) falsely counts as ghost-capable and `"ready"` and skips reserving a silver/Daedric backup.
4. `recharge.observe` (`recharge.py:126-130`) writes `saved_charge=0` without adding to `dull_weapons`, which `holdings.look` immediately overwrites with live shim `101.0`.
5. `holdings.Records` (`ui/holdings.py:92`) calls `official(self.folder)` without `session.plugins`, mis-prefixing DLC FormIDs; `apparel.Catalog.weapon_compare` and `preparation.broken_arm/_arms` still ignore charge; `chores.ready_weapon/armor` only run when `goal.success.ready` is True.

## Fix Plan
- Parse `ENCH` records in `state/catalog.py` (`enchant_cost`, `enchant_damage`, hostile non-damage flag) and pass `session.plugins` into `holdings.Records`.
- Compute `strikes_left`; award 0 magic credit when `strikes_left == 0` and rate charged weapons using actual enchant damage + `blow_rate(..., speed)` tapered when `strikes_left < 8`.
- Gate `hits_ghosts` and `weapon_readiness` on `strikes_left >= 1` and `dull_weapons`; have `recharge.observe` update `dull_weapons`.
- Unify `weapon_compare` and `preparation` on the charge-aware owner; gate `ready_weapon/armor` on `preparation.career`.
