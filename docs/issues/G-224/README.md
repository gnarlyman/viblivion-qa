**Game issue (original Oblivion bug, latent in Retail by the decompiled code; not 64-bit specific).** Crash after 10 h of play in `vanilla_new_evil_066`, build 415 (`qa-live-rc13`, e260a941), 2027-01-01 01:12:47.

**Crash:** `0xC0000005`, read of address `0xA8`, `Oblivion64.exe+0x323414` = `src/Oblivion/AI/Actor.cpp:11445`, `Actor::DoTrap`:

```cpp
DoDamage(fdamage, 0.0f, 0);
...
NiPoint3& center3D = Get3D()->m_kWorld.m_Translate;   // Get3D() == nullptr
```

Called from `TESTrapListener::Update`. Dump: `F:\ViblivionQA\dumps\kept\vanilla_new_evil_066\Oblivion64.exe.19040.dmp`.

**Who was hit (read from the dump):** `this` = `0004F9D4` `MS43StaffScampRef`, an Everscamp of "Whom Gods Annoy" that follows the player. Its parent cell is the player's own, `0002FB2C` (Fort Farragut). Its 3D is null.

**Where:** Fort Farragut, near the gas at about (1141, -38, -18).

**Likely way there (not proven):** `MS43ScampScript` calls `resurrect` ten seconds after an Everscamp dies, which takes its 3D away and attaches it again. A continuous trap still has it on its target list and hits it in between. A follower just moved through a door would do as well.

**Also unchecked in the same function:** the three later uses of `Get3D()` in the `bwasKilled` branch (`SetMotion`, `RemoveForce`, `AddExplosionImpulse`).

**Suggested fix:** take `NiAVObject* p3D = Get3D()` after `DoDamage`; without it skip blood, sound and push, and still do `TriggerPain` and `SetHit`.

**Repro idea, game only, NOT yet run:** any save, `coc FortFarragut` (or the cell `0002FB2C`), stand beside the gas trap, `player.placeatme 0004F9CD 5`, let them die in the gas; they resurrect themselves every ten seconds in it.

**Freshness:** `origin/main` (4b5297a4) has the same unchecked line. No open or closed PR on the fork covers it.

---

## Resolution (`gnarlyman/viblivion#123`, `qa-live-rc14` / Build `#417`)

- **Dump confirmation (`F:\ViblivionQA\dumps\kept\vanilla_new_evil_066\Oblivion64.exe.19040.dmp`):**
  - `this = 0x2857e610bb0`, live `Creature` vtable (`Oblivion64.exe+0x9ee0d0`), formID `0x0004F9D4` (`MS43StaffScampRef`), base `0x0004F9CD`, parent cell `0x0002FB2C` (Fort Farragut).
  - Callstack: `WinMain+0x1477 -> Main::OnIdle+0x895 -> TESTrapListener::Update+0x64 -> Actor::DoTrap+0x5c4` (`0x323414`: `addss xmm14, dword ptr [rax+0A8h]` with `RAX = 0` from `Get3D()`). Confirmed **not** a caller-side UAF.
- **Fix (`fix/g224-dotrap-null-3d` @ `77823d6107b296096d22b220ce8fa1494953be32`, stacked on `stack:actor-save` #92 `fix/g208-save-buffer-worn-marks`):**
  - Ready PR: https://github.com/gnarlyman/viblivion/pull/123 (`stack:actor-save`, `qa-soaking`).
  - Integrated into `integration/qa-live` @ `b77785ea9059fb4c685f5c8193da4e6eb0dd4f39` (`qa-live-rc14`, Build `#417`, `pe-audit ok: true`, `0` drafts).
  - Under `#ifdef VIBLIVION` in `Actor::DoTrap` (`src/Oblivion/AI/Actor.cpp`): guards null `apTrap`/`apTarget`, `ptrapRef`, `collidable`, `owner->getMotion()`; caches `pactor3D = Get3D()` after `DoDamage()` skipping blood/sound/pushback when null while still calling `TriggerPain(true, true)` and `apTarget->SetHit(true)`; re-fetches `pkilled3D = Get3D()` before `SetMotion`/`RemoveForce`/`AddExplosionImpulse` in `bwasKilled`.
- **Verification (standalone `@repro`: `ARTrapGasCloud01` `0004BC74` + `MS43StaffScamp` `0004F9CD` + `tai` + `Resurrect 0`, `--shim`, `fHarnessQuitAfter=12`):**
  - **Before (`V#15547`, Build `#415` `qa-live-rc13`):** `status=failed`, `exit_code=3221225477` (`0xC0000005`), `crash_at=Oblivion64.exe+0x323414`, `frames_run=275` (crashed immediately after `$s1.Resurrect 0`).
  - **After (`V#15549`, Build `#416` `g224-verify`):** `status=ok`, `exit_code=0`, `clean_quit=true`, `frames_run=841`, `10.0000 -> 8.3500 -> 6.1000 -> 9.8125` HP, `0` console/script errors.
  - **Integration (`V#15550`, Build `#417` `qa-live-rc14`):** `status=ok`, `exit_code=0`, `clean_quit=true`, `frames_run=842`, `10.0000 -> 8.6875 -> 6.4375 -> 9.8125` HP, `0` console/script errors.
  - **Smoke (`V#15551`, Build `#417` `qa-live-rc14`, `s_look_around`):** `status=ok`, `exit_code=0`, `clean_quit=true`, `11/11` shots, `2/2` saves, `premise_ok=true`, `0` console/script errors.
- **Certification:** `certified_build.json` updated to Build `#417` (`qa-live-rc14`) with `defer_while_game_running: true` (active careers left untouched). Ticket `#20` closed (`status=done`).
