# G-162 · Saved arrows record a stale shooter pointer (invalid form id)

**Game Issue (`viblivion`) / Save / Dangling pointer** · Open · found 2026-12-20 by the save scan

## Evidence

- AI session `sitv1_tactical_v2_200t` (build 323), checkpoint save `_t00938`.
  - Created arrows `FF001F03`, `FF001F04` and `FF001F05` (Steel Arrow `000229C1`) give shooter id `0x0CE162A8`.
  - Its mod index `0x0C` doesn't exist: the save loads only 11 plugins (`0x00`-`0x0A`). Certain.
  - At `_t00893` the same arrows gave shooter `FF001DA9`, a Bandit Bowman (base `00069AD3`). That actor is still in the `_t00938` save.
- `ArrowProjectile::SaveGame` writes `pShooter->GetFormID()` without checking the pointer, and nothing found clears `pShooter`.
  So the save read a freed or reused shooter object (inferred). This is the same class as [G-156](../G-156/README.md), but a field read, not a virtual call, so it doesn't crash.
- The session crashed later (`0xC0000005`, two dumps in its `crash\` folder). Their link to this is not yet checked.
- On load, `LoadNumericIDArrays` → `ConvertNumericID` turns the bad id into 0. 75 saves in 9 descendant sessions carry the 0 at form-id index 11006. That part is harmless.
- No Retail golden shows this, but Retail saves have few arrows.

Full scan notes: [`savescan_FINDINGS.txt`](savescan_FINDINGS.txt).

## Next

- Check what frees or moves the Bandit Bowman `FF001DA9` between `_t00893` and `_t00938`. It is still saved, so it may have been reallocated.
- Check whether the arrow keeps a raw pointer where vanilla kept a handle or a form id. Is this x64-specific?
- Repro: have a bowman shoot arrows that stick in the world, kill or disable the bowman (or let the cell unload), then save.

## Diagnosis · 2026-12-20

**Cause (certain for the repro, inferred for the session):** use-after-free of `ArrowProjectile::pShooter`. Vanilla bug, not x64-specific.
- `pShooter` is a raw `Actor*` (`+0x78` in 1.2.0416). Vanilla `SaveGame` `0x006099D0` reads `[pShooter+0xC]` with only a null test (disassembled). Nothing clears it: not `Actor::~Actor`, not `ReferDestructorNullOut`, not `CleanUpOtherMobileObjects`.
  - Between `LoadGame` and `InitLoadGame` the field holds a form ID. That is not the bug: `InitLoadGame` resolves it before any save.
- In the session the three arrows were stuck in the player (collision type `STATE_STICK_ACTOR`, collidee `00000014`), so they went with the player when it fast-travelled from `00007B5C` to the Market District.
- The bowman `FF001DA9` is a created actor. When its exterior cell left the buffer, `TESObjectCELL::UnLoadAllTempData` ran `UnloadForm` and then `delete`.
  - `UnloadForm` keeps the bowman's state, which explains why it is still in the `_t00938` save (964 bytes vs 1399).
- The autosave then read the form ID from freed memory: `0CE162A8`. That value is probably reused heap bytes. Not verified.
- Vanilla's pool allocator often leaves the old ID at `+0xC`, so Retail would usually save the right ID by luck (inferred).

**Repro** ([`g162_repro.txt`](g162_repro.txt), host [`s_g162_arrow_shooter_save`](../../../scenarios/scripts/s_g162_arrow_shooter_save.txt), decoder [`arrows.py`](arrows.py)):
- Run in `weye.ess` with `--shim`. The bowman `0003DC47` shoots the god-mode player for 20 s. Then `coc WarehouseLock`, `pcb`, `coc SkingradMagesGuild`, `pcb`, `save g162probe`.

| Run | Build | Heap | Saved shooter of stuck arrows |
|---|---|---|---|
| V#13642 | 337 main `515fed2` | normal | `044FA320` ×7 (not a form) |
| V#13662 | 337 main | normal | `0` ×5 (freed bytes happened to be 0) |
| V#13664 | 337 main | `--guard-heap 1` | crash `0xC0000005` during `save g162probe` (save stops at 256 KiB) |
| V#13645, V#13663 | 346 fix `96b9baf` | normal | `0` ×6, ×5 |
| V#13665 | 346 fix | `--guard-heap 1` | `0` ×7, save complete |

- The bowman `FF0008FD` is still in every probe save, through the `UnloadForm` buffer, as in the session.
- Smoke: `s_combat_knockback_ragdoll_block` and `s_look_around` give the same metrics on 337 and 346: V#13652/13649 and V#13653/13648.
- The session's crash dumps are unchecked: no debugger on the host.

**Fix:** fork PR [gnarlyman/viblivion#43](https://github.com/gnarlyman/viblivion/pull/43) (`96b9baf`).
- New `ArrowProjectile::ClearShooter(Actor*)`, guarded by `#ifdef VIBLIVION`, nulls `pShooter` on arrows in all four process lists.
- `Actor::~Actor` calls it next to `ReferDestructorNullOut`.
- Trade-off: the arrow loses its shooter (saved as 0, as on load when the shooter is missing).
