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
