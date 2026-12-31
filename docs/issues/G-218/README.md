**Class:** Game Issue candidate (dead bodies / Havok ragdoll). Seen on build 408 in the soak careers. **Not yet compared with Retail**, so it is not known whether the original game does it too.

### What happens
A dead creature's reference stays where it is, but its drawn body leaves it and sinks through the ground without end, at a steady rate of about 0.29 units a frame (17 units a second), for as long as the area is loaded. It stops while the area is unloaded and goes on at the next visit. The body can then neither be seen nor searched.

### Why it matters
`vanilla_new_evil_025` (Veyrala) cannot finish "The Forlorn Watchman" (MS06). The Small Key is on Gable the Traitor (`000366BB`), whose body has sunk far below the shore beside the wreck. Stage 80 needs that key.

### Measured (shim: `pos` = reference, `mid`/`rad` = middle and radius of the drawn body)
| Body | Base | Reference | Middle of the body, first to last | Radius |
|---|---|---|---|---|
| `000366BB` Gable the Traitor | `000366BA` (wraith) | 114423, -63230, 686 | z 522 to -1962 | 832 to 2901 |
| `000055B2` Spectral Sailor | `000055AC` (wraith) | -194471, -32567, 198 | z 285 to -4997 | 90 to 5357 |
| `000055B1` Spectral Sailor | `000055AC` | -194176, -32757, 58 | z -80 to -4254 | 301 to 4475 |
| `0000BA89` Skeleton, placed dead | `0001E798` | -165545, -35508, 3896 | z 3152 to -15377 | 782 to 19307 |
| `000C469C` Skeleton, placed dead | `0001E58D` | 181422, -25222, -717 | z -3144 to -10258 | 2454 to 9567 |
| `000C4A64` Skeleton, placed dead | `0001E798` | 20558, 33405, 696 | z -252 to -1272 | 1020 to 2039 |
| `FF00192F` Will-o-the-Wisp | `0001E64A` | 85019, -127490, -2 | z -177 to -19471 | 301 to 19650 |
| `FF001FE6` Ancient Ghost, inside the wreck | `0005D2BC` | 2517, 2122, 7132 | z 7007 to 6503 | 308 to 812 |

A whole body has a radius of 50 to 200. Sampled: every 15th record of the last six sessions of six careers.

A second group is torn but does not sink: the skeletons `00009400` and `00009487` near -51529, 10467, 6901 (radius 632 to 868 and about 370).

### How it starts
- `000055B2`: whole at the first sight of it (radius 90), then it sinks at once.
- `000366BB`: last seen alive at 115169, -62037, 154. It died while the player was far away. On the next visit the reference was at 114423, -63230, 686, and the drawn body reached from there to about 115163, -62022, the place where it was last seen alive. So the limbs may have been put at an old place. This is a guess, not a finding.

### Where to look (guess)
The pose of a dead body that is put back when an area loads: `Actor` start-up in `Actor.cpp` (`bDeadFlag`, `GetRagDollData`, `GetSavedHavokData`, `DoKnockDown`), `HighProcess::FinishDying`, `RagDollData.cpp`.

### Candidate for a repro with the game alone (not tried yet)
From any save, in the console: `player.moveto 0000BA89`. The skeleton placed dead there should lie on the ground. Watch it for a minute.

### Records
- Saves: `E:\ViblivionQA\ai_sessions\_nodes\vanilla_new_evil_024_t21282` (before the first visit with the dead Gable), `vanilla_new_evil_024_t21610` (after it).
- Raw records: `E:\ViblivionQA\ai_sessions\vanilla_new_evil_024\chapters`, turns 21495 onwards; `vanilla_new_evil_020`, turns 60 to 7701.

## Retail `1.2.0416` vs `viblivion` Build `#409` (`origin/main`) vs Build `#410` (`qa-live`) A/B/C Verification (2026-12-31)

**Verdict: Confirmed 1:1 Vanilla Oblivion `1.2.0416` parity (Original Oblivion `1.2.0416` Havok / NIF bug — NOT a `viblivion` regression).** No `viblivion` C++ physics changes are warranted; AI-play bypass for unreachable sunken bodies is handled in `AI-1064` (`PR #359`).

| Case | Setup | Retail `1.2.0416` | `viblivion` Build `#409` (`origin/main+g217`) | `viblivion` Build `#410` (`integration/qa-live`) | Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1 (`s_g218_live_t21282`)** | Load `vanilla_new_evil_024_t21282\save.ess` (`ref = (114423.29, -63229.66, 685.91)`, cell `(27, -16)`, `terrain_z = 686.44`; inactive `0x1F` `HavokData` at `(115156.33, -62041.69, 236.63)`, cell `(28, -16)`, `+80.45` u above `terrain_z = 156.18`), run `player.moveto 000366BB`, wait ~47 s | Wakes (`0x37`, `cFlags=0x01`), sinks `236.63 -> 97.25 (t0) -> -703.41 (qa_end)` (`Δz = -800.66`), **`lv = (0.0, 0.0, -17.165)`** | Wakes (`0x37`, `cFlags=0x01`), sinks `236.63 -> 97.81 (t0) -> -723.41 (qa_end)` (`Δz = -821.22`), **`lv = (0.0, 0.0, -17.165)`** | Byte-identical to `#409`: `97.81 -> -723.41`, **`lv = (0.0, 0.0, -17.165)`** | **Match (1:1 Vanilla)** |
| **2 (`s_g218_wraith_gable`)** | Kill `000366BB` inside `Emma May`, unload via `coc AnvilMagesGuild`, reload | Settles on ship deck (`z = 6514.27`, inactive `cFlags=0x00`) | Settles on ship deck (`z = 6511.42`, inactive `cFlags=0x00`) | Byte-identical to `#409` (`z = 6511.42`, inactive `cFlags=0x00`) | **Match (no sink)** |
| **3 (`s_g218_skeleton_ba89_v2`)** | `coc SmokeHoleCaveExterior` (`44078`, `(-41, -9)`) then `player.moveto 0000BA89`, wait 45 s | Motionless on grass (`ref.z = 3889.98`, `terrain_z = 3881.65`) | Motionless on grass (`ref.z = 3889.98`, `terrain_z = 3881.65`) | Motionless on grass (`ref.z = 3889.98`, `terrain_z = 3881.65`) | **Match (no sink)** |

*(Standalone repro note: `player.moveto 0000BA89` alone from another cell fails with `Item '0000BA89' not found` on both engines because `0000BA89` is non-persistent; `coc SmokeHoleCaveExterior` must be run first to load cell `44078`.)*

### Root Cause (Original Oblivion `1.2.0416` NIF / Havok)
- `meshes\creatures\wraith\skeleton_lord.nif` (and `wraith\skeleton.nif`) contains 0 ragdoll `bhkBlendCollisionObject`s and 1 `bhkCollisionObject` (`block 389`) wrapping `bhkRigidBody` (`block 388`) with `filter = 0x00000000` (`L_UNIDENTIFIED`, non-ragdoll hitbox) and **`m_linearDamping = 20.0f`** (`+0xB4` in `bhkRigidBodyCinfo`).
- When an ethereal creature dies while unloaded / before `HighProcess::FinishDying` detaches Havok and persists `EXTRA_SAVEDMOVEMENTDATA`, `TESObjectREFR::LoadHavokData` (`src/TESShared/TESObjectREFR.cpp:7449`) unconditionally calls `if (IsActor()) bhkWorld::SetMotion(pNode, hkMotion::MOTION_DYNAMIC, true, false);` on cell attach. That converts the normally-keyframed hitbox into a dynamic body whose terminal velocity under gravity and `linearDamping = 20.0` is `-(49.05 / 20.0) * 6.999125 = -17.1653 u/s` (`0.286 u/frame` at 60 Hz), while the actor's root `NiNode` stays at `ref.pos` (producing `mid.z + rad == ref.z`).
- Exterior skeletons (`0000BA89`) only sink once an active ragdoll bone slips below the one-sided `bhkTriSampledHeightFieldBvTreeShape` terrain heightfield (`bhkBackfaceCollisionListener::CheckBackface` rejects upward-facing backface hits from underneath).
