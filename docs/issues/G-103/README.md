# ~~G-103: 3rd-Person Camera Zooms Out Farther Than Vanilla and Snaps to 1st-Person Without Interpolation on Fast Scroll-In~~

| Field | Value |
|---|---|
| **ID** | `G-103` |
| **Domain** | **Non-Issue — Original Vanilla Oblivion Design (`1.2.0416` Parity)** + **Out-of-the-Box Display/FOV Default Difference (`bNativeResolution` / `VideoMenu` FOV)** |
| **Classification** | Symptom 1 (farther max zoom): **Non-Issue (Display/Aspect Hor+ & FOV Settings, exact `600.0` unit ceiling)**; Symptom 2 (fast scroll-in snap): **Non-Issue (Benign Vanilla Behavior, NOT a `G-95` / PR `#100` regression)** |
| **Status** | **RULED NON-ISSUE (Confirmed 1:1 Retail `1.2.0416` Parity on `origin/main` `58815c5` `build_id=121`)** |
| **Tested Builds** | `viblivion` `origin/main` `58815c5` (`build_id=121`, includes merged [`new-coke/viblivion#100`](https://github.com/new-coke/viblivion/pull/100) `f10f8d6`) vs Retail `1.2.0416` (`Oblivion.unpacked.exe`); zero open/merged upstream PRs alter 3rd-person wheel zoom or POV snap |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |
| **Scenario / Guard** | [`s_g103_third_person_zoom.txt`](../../../scenarios/scripts/s_g103_third_person_zoom.txt) *(scratch-verified via `E:\ViblivionQA\scratch\g103\`; `mouse_wheel` verb not yet in `tools/`)*; chase-cam XY lerp guarded by [`s_phys_chase_cam_lerp`](../../../scenarios/scripts/s_phys_chase_cam_lerp.txt) (`R#7526` vs `V#7566`) |

## Summary Verdict

Both parts of the user report match **vanilla Oblivion `1.2.0416`** cleanly in code, binary constants, and controlled runtime measurements at both **60 Hz** and **240 Hz**:

1. **Symptom 1 ("scrolling out in 3rd-person appears to allow zooming farther than vanilla") — Non-Issue (Exact `600.0` Unit Parity; Widescreen `bNativeResolution` & `Field of View` UI Explain the Visual Illusion):**
   - Both engines clamp `vanityModePos.y` and `fChaseDistance` identically to `[30.0, 600.0]` (`fVanityModeWheelMin = 30.0f`, `fVanityModeWheelMax = 600.0f`, `fVanityModeWheelMult = 0.1f`, i.e., `12.0` units per `±120` detent). In controlled `640x480` (`FOV 75°`) and `1280x720` (`FOV 75°`) tests on Talos Bridge, Retail and `viblivion` settle identically at `vanity_y = 600.0000` (`cam_d = 600.27 u` from eye target) and render the character at identical pixel height (`84 px / 17.50% H` at `640x480`; `127 px / 17.64% H` at `1280x720`).
   - **Why `Oblivion64.exe` *looks* zoomed farther out-of-the-box:**
     - **Default `bNativeResolution=1` (`Renderer.cpp:647-652`):** Retail `Oblivion.exe` ignores `bNativeResolution` and defaults to `640x480` (`4:3`), whereas standalone `Oblivion64.exe` defaults `bNativeResolution:Display = true` (also present as `bNativeResolution=1` in local `Documents\My Games\Oblivion\Oblivion.ini` alongside `iSize W=640, iSize H=480`). Standalone `Oblivion64.exe` therefore fills the desktop/usable screen (`1904x1041`, `~1.83:1` in our `vib_60_native` run, or `16:9` / `21:9` fullscreen). Because `SceneGraph::SetCameraFOV` (`SceneGraph.cpp:146-154`, matching Retail `0x00411160`) applies **Hor+** scaling (`fScale = 0.75 / (H/W)`), horizontal FOV widens from **`75.0°`** (`4:3`) to **`91.3°`** (`16:9`) / **`92.9°`** (`1904x1041`) — shrinking the character's width share from **`4.06%`** to **`2.99%`** and showing ~37% wider scenery flanks at the same `600.0` camera distance.
     - **Options -> Video `Field of View` slider (`VideoMenu.cpp:909, 1294`):** `Oblivion64.exe` exposes `fDefaultFOV` (`55°..110°`) in the UI. Raising FOV from `75°` to `95°` (`vib_60_fov95`) expands `HFOV` to `111.0°` (`VFOV = 78.6°`) and shrinks the character to **`90 px` (`12.50% H`, ~29% smaller)**, creating the appearance of zooming out to `~847` units.
   - **No `[Camera]` INI setting is involved:** Read-only inspection of `Documents\My Games\Oblivion\Oblivion.ini` and `Oblivion_default.ini` confirms no `[Camera]` zoom bounds exist (`fChaseDeltaMult:HAVOK = 0.05` is solely `bhkWorld::fChaseDeltaMultPerFrame` for physics step delta smoothing in `TES.cpp:445`, not camera zoom).

2. **Symptom 2 ("scrolling in quickly snaps straight to 1st-person from a distance without interpolating") — Non-Issue (Original Vanilla `1.2.0416` Behavior; Unchanged by `G-95` / PR `#100`):**
   - In `PlayerCharacter::Update` (`PlayerCharacter.cpp:5046-5072` vs Retail `0x00671A32..0x00671AA4`), scrolling in immediately reduces `vanityModePos.y -= zoom * 0.1f` and, as soon as `!bVanityMode && vanityModePos.y < fVanityModeWheelMin (30.0f)`, **immediately calls `SetFirstPerson(true)`** (`PlayerCharacter.cpp:3419`, Retail `0x0066C580`), toggling `b3rdPerson = false` (`+0x588` Retail / `+0x664` x64) and `Show1stPerson(true)` on that exact frame.
   - Meanwhile, `PlayerCharacter::UpdateChaseCamera` (`PlayerCharacter.cpp:8697-8785` vs Retail `0x0065F080..0x0065F3DA`) smooths small 3rd-person scroll-in steps (`>= 30.0`) indirectly via `chaseCameraPos` XY/3D lag (`fChase3rdPersonXYMult = 4.0f`, calibrated across framerates by PR `#100`'s exponential decay — `600 -> 588` settles to `599.18 u` after `16.7 ms` in both `60 Hz` and `240 Hz`) while omitting `fChase3rdPersonZUnitsPerSecond` inward (`if (fhitDistance <= fChaseDistance) fChaseDistance = fhitDistance;`).
   - Whenever a fast scroll-in burst pushes `vanityModePos.y < 30.0f` (e.g. `>= 10` notches from default `150.0`, or `24` notches `+2880` from `314.0`), `SetFirstPerson(true)` skips `UpdateChaseCamera` on that frame and **snaps directly from `chase_dist = 312.12 u` to 1st-person fists in 1 single frame** with 0 frames of inward Z interpolation — identically across **Retail `1.2.0416`**, **`viblivion 60 Hz`**, **`viblivion 240 Hz`**, and the real Win32 **`WM_MOUSEWHEEL` -> `SDL2.dll`** path (`vib_60_wmwheel`).

---

## Visual Evidence

### Max Zoom-Out (`600.0` Units): Retail `4:3` vs. `viblivion` Native Widescreen & VideoMenu FOV

![Max 3rd-Person Zoom Comparison Grid](max_zoom_comparison_grid.png)

### Fast Scroll-In Burst (`+2880` / 24 Notches in 1 Frame from `314.0u`): Instant 1-Frame Snap

![Fast Scroll-In Burst Instant 1-Frame Snap Strip](fast_scroll_snap_strip.png)

### Full Camera Distance Trajectory (`Retail 60 Hz` vs. `viblivion 60 Hz` vs. `viblivion 240 Hz`)

![3rd-Person Zoom Trajectory Plot](zoom_trajectories_plot.png)

---

## Code & Binary Audit (`origin/main` `58815c5` vs. Retail `1.2.0416`)

| Subsystem | `viblivion` (`58815c5` / `Oblivion64.exe`) | Retail `1.2.0416` (`Oblivion.unpacked.exe`) | Parity Verdict |
|---|---|---|---|
| **GMST zoom constants** | `src/TESShared/AIFormulas.cpp:831-907`: `fVanityModeDelay=0.5f`, `fVanityModeWheelMult=0.1f`, `Min=30.0f`, `Max=600.0f`, `Default=150.0f`, `ForceDefault=300.0f`, `DeadMin=75.0f`, `fChase3rdPersonZUnitsPerSecond=300.0f`, `XYMult=4.0f` | `0x009E7CCF..0x009E81xx` (`Oblivion.esm` adds no overrides) | **Exact match** |
| **OS wheel input** | `SDL2.dll` `0x1800EFF9C` (`WM_MOUSEWHEEL` `HIWORD(wParam)/120.0f`) -> `0x1800281E0` (`SDL_SendMouseWheel` fractional accumulator) -> `src/Port/SDL/InputSDL.cpp:124` (`s_iWheel += e.wheel.y * 120`) -> `XControls.cpp:401` -> `Controls::GetMouseAxis(3)` (`+0x1ED8`) | DirectInput8 `DIMOFS_Z` (`±120`/detent) -> `0x00403190` (`+0x1B28`) | **Exact notch parity** *(sub-120 precision wheels accumulate in SDL2 until `±1.0`)* |
| **Wheel zoom & `<30` snap** | `src/Oblivion/AI/PlayerCharacter.cpp:5046-5083` (`vanityModePos.y -= zoom * 0.1f`; `!bVanityMode && < 30 -> SetFirstPerson(true)`; clamp `<= 600.0f`) | `0x00671A32..0x00671AC5` | **Exact match** |
| **`SetFirstPerson`** | `PlayerCharacter.cpp:3419-3432` (`b3rdPerson` at `+0x664`, `bSnapChaseCamera = true`, `UpdateCamera(0)`, `Show1stPerson`) | `0x0066C580..0x0066C5F4` (`b3rdPerson` at `+0x588`) | **Exact match** |
| **Chase camera Z / XY** | `PlayerCharacter.cpp:8697-8785` (`chaseCameraPos` exponential XY/3D lag at `4.0/s` via PR `#100`; `fhitDistance <= fChaseDistance` snaps `fChaseDistance`, `300 u/s` cap only outward, clamped `[30, 600]`) | `0x0065F080..0x0065F3DA` (`fcom` at `0x0065F362` branches around `300*dt` add when zooming in) | **Exact 60 Hz & 240 Hz match** |
| **Display aspect & FOV** | `Renderer.cpp:647-652` (`bNativeResolution=true`), `SceneGraph.cpp:146-154` (Hor+ `0.75 / (H/W)`), `VideoMenu.cpp:909, 1294` (`55..110°` UI slider) | `640x480` `4:3` default, Hor+ `0x00411160`, no UI FOV slider or `bNativeResolution` | **Cause of perceived wider view** |

---

## Differential Runtime Verification (`E:\ViblivionQA\scratch\g103\`)

Deterministic Talos Bridge runs driven by `dinput8.dll` (`G103_RETAIL_TRACE`) and 64-bit `SDL2.dll` shim (`G103_TRACE_LOG`, `G103_REL_SHOTS`) executing `s_g103_third_person_zoom.txt` (plus real Win32 `PostMessageW(WM_MOUSEWHEEL)` verification in `vib_60_wmwheel`):

| Run | Resolution / Settings | Max `vanity_y` | Settled Max `chase_dist` | Player BBox @ Max Zoom (`600u`) | `HFOV` / `VFOV` | Single `-12u` (`600->588` @ `+16.7ms`) | `+2880` Burst (`312.1u`) | Hold-`R` Vanity Clamp |
|---|---|---|---|---|---|---|---|---|
| `retail_640` | Retail `640x480` (`4:3`, `FOV 75°`) | `600.0000` | `599.9773` | `84x26 px` (`17.50% H`, `4.06% W`) | `75.0° / 59.8°` | `599.1627` | **1-frame snap** (`b3: 1->0`) | Stays `3rd` @ `30.0u` |
| `vib_60_640` | `Oblivion64` `60 Hz` `640x480` (`FOV 75°`) | `600.0000` | `599.9773` | `84x26 px` (`17.50% H`, `4.06% W`) | `75.0° / 59.8°` | `599.1790` | **1-frame snap** (`b3: 1->0`) | Stays `3rd` @ `30.0u` |
| `vib_240_640` | `Oblivion64` `240 Hz` `640x480` (`FOV 75°`) | `600.0000` | `599.9759` | `84x26 px` (`17.50% H`, `4.06% W`) | `75.0° / 59.8°` | `599.178` (`+4f`) | **1-frame snap** (`b3: 1->0`) | Stays `3rd` @ `30.0u` |
| `retail_1280` | Retail `1280x720` (`16:9`, `FOV 75°`) | `600.0000` | `599.9773` | `127x39 px` (`17.64% H`, `3.05% W`) | `91.3° / 59.8°` | `599.1627` | **1-frame snap** (`b3: 1->0`) | Stays `3rd` @ `30.0u` |
| `vib_60_1280` | `Oblivion64` `60 Hz` `1280x720` (`FOV 75°`) | `600.0000` | `599.9773` | `127x39 px` (`17.64% H`, `3.05% W`) | `91.3° / 59.8°` | `599.1790` | **1-frame snap** (`b3: 1->0`) | Stays `3rd` @ `30.0u` |
| `vib_60_native` | `Oblivion64` `bNativeResolution=1` (`1904x1041`, `FOV 75°`) | `600.0000` | `599.9773` | `184x57 px` (`17.68% H`, `2.99% W`) | `92.9° / 59.8°` | `599.1790` | **1-frame snap** (`b3: 1->0`) | Stays `3rd` @ `30.0u` |
| `vib_60_fov95` | `Oblivion64` `1280x720`, `VideoMenu FOV 95°` | `600.0000` | `599.9773` | `90x28 px` (`12.50% H`, `2.19% W`) | `111.0° / 78.6°` | `599.1790` | **1-frame snap** (`b3: 1->0`) | Stays `3rd` @ `30.0u` |
| `vib_60_wmwheel` | `Oblivion64` real `WM_MOUSEWHEEL` (`-120`, `-30x4`, `+2400`) | `194.000` | — | — | `75.0° / 59.8°` | `-30x4` triggers `-1` on 4th (`182->194`) | **1-frame snap** (`189.7u -> 1st`) | — |

Across all 718 post-setup frames (`af=2200..2917`):
- `Retail 60 Hz` vs `viblivion 60 Hz`: `max |Δvanity_y| = 0.0000`, `max |Δchase_dist| = 0.1061`, `0` `b3rdPerson` diffs.
- `Retail 60 Hz` vs `viblivion 240 Hz`: `max |Δvanity_y| = 0.0000`, `max |Δchase_dist| = 0.2738`, `0` `b3rdPerson` diffs.

## Standalone Parity Reproduction Check

1. Launch standalone `Oblivion64.exe` and Retail `Oblivion.exe` from any save outdoors (or `weye` -> `coc ICTalosBridge03`).
2. Tap `R` to enter 3rd-person, scroll all the way out (~38+ wheel notches past default `150` -> `600` max), and observe both cap identically (`SetConsole` / FOV differences explain any wider field of view when `bNativeResolution=1` or `Field of View > 75°` in Options -> Video).
3. From max or mid 3rd-person zoom, flick the scroll wheel rapidly inward (`>= 10` notches in one frame from default `150`, or `25+` notches from `314+`): both `Oblivion64.exe` and Retail `Oblivion.exe` immediately switch straight to 1st-person on that frame without first zooming the 3rd-person camera inward to `30.0`.
4. To verify Vanilla `4:3` `75°` framing in `Oblivion64.exe`, set `Field of View` to `75` and `Resolution` to `640x480` (non-Native, `bNativeResolution=0`) in Options -> Video.

## Next Action

- **No engine fix required** in `new-coke/viblivion`. Close `G-103` as **Non-Issue (Vanilla Parity)** in [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md).
- *(Optional QA backlog)* Port `mouse_wheel <dz>` support from `E:\ViblivionQA\scratch\g103\` into `tools/retail_standins/dinput8.cpp` and `tools/vib_shim/vib_sdl2_shim.cpp` and index [`s_g103_third_person_zoom.txt`](../../../scenarios/scripts/s_g103_third_person_zoom.txt) in `scenarios/index.json` if regression coverage for scroll-wheel zoom is desired.
