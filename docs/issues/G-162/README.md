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
