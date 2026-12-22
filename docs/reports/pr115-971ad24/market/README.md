# PR #115 · Why a lightly drawn scene can be slow

**Failed · Game issue, rendering and animation.** The linear duplicate check in `ScopedPresentation::SaveNode` is a confirmed CPU bottleneck. Active actor skeletons make the list long. The second walk through the same skeletons repeats much of the work. Turning away removes draw calls while the engine still processes the actors. The slowdown survived disabling #113's render thread. The original player's trigger and any lasting slowdown that requires a restart remain **unverified**.

[Caller counts and timing windows](windows.csv) · [Run and executable identities](runs.csv) · [Raw logs](samples.zip) · [Build snapshot](pin.json)

## The link to the supplied profile

On [the Market District route](morning.txt), V13378 entered The Copious Coinpurse and returned at different times of day. No actors were added. In a representative morning frame, 34 non-player actor presentations added 3,490 of 3,693 distinct nodes. They caused **12,143,654 of 12,311,298 comparisons (98.6%)** across all their calls. Vulkan reported 840 draws on present 3,000 in this window. [The same route in V13373](V13373-visit3.png) also reached 3,693 nodes.

| Caller in the morning frame | Calls | New nodes | Pointer comparisons |
|---|---:|---:|---:|
| Entity transform walk | 3,679 | 3,679 | 6,799,635 |
| Bottom-up bounds walk | 2,962 | 0 | 5,448,694 |
| Ancestor walk | 192 | 12 | 55,586 |
| Subtree saving | 2 | 2 | 7,383 |
| Havok callback | 0 | 0 | 0 |
| Total | 6,835 | 3,693 | 12,311,298 |

The actor count groups work by the object being presented. The table groups the same work by call site. The bounds walk accounts for 44.3% of comparisons here. The supplied 510-sample profile attributed 18.0% of render samples to that walk and 39.4% to SaveNode, a ratio of 45.7%. Inclusive stack samples and comparison counts measure different things. The similarity supports the diagnosis without proving the two scenes had the same objects or timings. The profile's 39.4% is about 63% of non-idle render samples. It cannot be added to the nested bounds percentage.

### Code path on the pinned local source

1. `src/Oblivion/Misc/Main.cpp:1180–1220,4202–4210` hands off the render job and waits for release. `DrawWorld` constructs the presentation scope on the drawing thread. At lines 974–992 the release restores the scene before waking the simulation. A delay here can leave main waiting and the graphics worker short of work.
2. `src/Oblivion/Misc/SimInterp.h:1236–1275,1420–1437,1494–1527` captures high-process actors and projectiles. With interpolation enabled, a usable pair of snapshots in the same cell and alpha below one, the draw path walks actors with live 3D. That loop has no camera-frustum rejection. The engine needs updated bounds for subsequent culling.
3. `PresentEntity` at lines 1806–1958 checks the snapshot pair and walks the hierarchy, up to 4,096 nodes per entity. Each applicable node needs its original pose saved before the temporary pose is written. Line 1919 calls `SaveNode`. At lines 1758–1778 a new node searches every earlier entry. With N distinct nodes the first insertions alone take N(N−1)/2 pointer comparisons. All actors in the draw share this list.
4. Lines 1955–2009 revisit internal nodes to recompute bounds, then the ancestors. Even a duplicate searches from the beginning. The zero new nodes in this sample do not justify removing the second save everywhere. The transform pass skips some ragdoll and particle nodes. `SaveNode` can also upgrade `restoreLocal` on a hit.
5. Other possible inputs include active Havok bodies (`src/BSHavok/bhkWorld.cpp:382–425`), active animated cell objects, effects, projectiles and camera subtrees. The counters rule those out as dominant contributors in the measured frame. `Restore` iterates backwards and clears the vector at lines 1648–1666. The list starts fresh each draw.

**Recommendation.** Keep the owning vector and its reverse restore order. Index by raw node pointer into that vector for the life of one presentation. Preserve the first saved transforms and bounds, promote the restore flag on later hits, and clear the index with the vector. The [experimental change](diagnostic.diff) includes measurement code. It has only been tested as a diagnostic control. Correctness across ragdolls, particles, mounts and camera transitions needs separate validation.

## Controlled reproduction

In Oblivion64.exe, load a game and paste [the standalone reproduction](reproduce.txt) into the console with Ctrl+V. It moves to Talos Bridge, enables interpolation at 90 Hz and introduces 10 guards at a time. Watch frame time after each group and after the camera turns away. The script restores the original world. A PASS checks placement. Check frame time independently. An optimized build can stay fast throughout.

| Added guards | Actor trees | Distinct nodes | Comparisons | Median presentation, scan | Median presentation, lookup |
|---:|---:|---:|---:|---:|---:|
| 0 | 6 | 666 | 451,100 | 1.17 ms | 0.42 ms |
| 10 | 16 | 1,816 | 3,231,980 | 6.89 ms | 1.11 ms |
| 20 | 26 | 2,966 | 8,359,506 | 17.03 ms | 1.84 ms |
| 30 | 36 | 4,116 | 15,832,386 | 31.37 ms | 2.65 ms |
| 30 behind camera | 36 | 4,116 | 15,832,386 | 31.81 ms | 2.64 ms |

The [controlled route](crowd.txt) used V13379 for actor counts and V13353/V13356 for the scan and lookup, with only Main.cpp unoptimized. The counts matched in these runs. In lookup mode the comparison column estimates what the old scan would have done using each node's insertion index. Each group of ten guards contributed 1,150 nodes. The last ten added 7.47 million comparisons, versus 2.78 million for the first ten.

| Facing the guards | Same guards behind the player |
|---|---|
| ![30 guards](V13353-hold30.png) | ![Looking away](V13353-away.png) |

- **Failed** · Without any game probe, V13362 averaged **38.73 ms (25.82 FPS)** at 30 guards and [36.85 ms looking away](V13362-away.png). The latter interval included two 1,160-draw summaries. V13353 measured 36.89 ms with the crowd in view and 35.83 ms facing away. With interpolation switched off in the same session, the away window took 4.35 ms and recorded zero saved nodes.
- **Failed** · V13357 with `VIBLIVION_OPT=RenderThread=0` still took 38.21 ms facing the crowd and 36.63 ms away. The engine confirmed the switch. The Vulkan submission worker remained enabled. This rules out needing the render-thread handoff to trigger the expensive scan. Both revisions include the rest of #113.
- **Passed** · Lookup control. With full optimization, median presentation time at 30 guards fell from 4.69 to 0.96 ms in V13360/V13361. Mean frame time fell from 9.20 to 5.44 ms. A serial comparison of uninstrumented optimized main V13358 and local V13359 gave 3.18 and 8.73 ms. The optimized game did not reach 24 FPS in these tests.

## Does it stay slow until restart?

**Unverified** · I could reproduce the expensive work and change its cost within a single process. I could not reproduce a persistent collapse that cleared only on restart. The supplied stack capture has no healthy comparison from the same process or node counts. A rare condition raising the number of high-process actors, increasing skeleton complexity or adding another source of work remains possible.

- **Market route with no spawned actors.** V13378 touched 28 non-player actor trees initially, 27 on the noon return, 31 on the midnight return and 34 on the morning return. V13380 repeated the same counts of distinct nodes and median comparisons on the mixed build. Mean frame time rose from 20.55 ms at entry to 29.36 ms on the morning return. The scope alone took a median 25.03 ms then. Three seconds later it fell to 21.41 ms. These visits use scripted clock changes, so the order and the time of day are confounded. They do not prove a particular schedule or a leak.
- **Cell changes.** During [six market visits](returns.txt) in V13369, the morning scope dropped from 3.75 ms to 0.09 ms [inside the shop](V13369-shop4.png) without restarting. Each shop visit fell to 300–391 nodes. The fresh market walk in V13373 again reached 3,693. The [initial market setup](market.txt) also ran with a scan (V13349 optimized, V13351 mixed) and lookup (V13352 mixed). With 3,001 nodes the mixed scope took 17.34 and 1.94 ms respectively. 
- **Restart.** Right after saving in [V13373](V13373-morning.png), the optimized scope took 3.14 ms with 3,396 nodes. [A fresh process, V13375](V13375-morning.png), loaded that same save and took 3.01 ms with 3,396 nodes. Interpolation off dropped it to 0.0035 ms. Counts changed as NPCs moved. The saved game SHA-256 starts with `f11a896eb2c2`.
- **Pause.** [V13372](reload.txt) opened the console on world-relative frame 400 and closed it on frame 490. Mean frame time was 28.52 ms before the pause and 26.07 ms afterwards, with 3,001 and 3,005 nodes. The [morning reload](day.txt) gave 29.56 ms locally in V13374 and 4.81 ms on main V13376. These unoptimized runs failed during shutdown. Treat their pre-quit evidence as provisional.

### If it recurs

Before restarting, keep the FPS display visible and the camera still. Record the original frame time, save identity, build configuration, plugin list and process uptime. If physics interpolation is already on, paste [this in-place check](incident.txt) into Oblivion64.exe. It leaves the location, clock rate and frame cap alone. It runs six seconds each with the existing setting, interpolation off, then interpolation on. The game restores the setting. V13377 verified the three phases with 3,209, zero and 2,812 saved nodes respectively. The test has no numeric assertions. Its DONE message means the inputs ran.

- If performance recovers only while interpolation is off, collect a fast and slow stack trace at the same spot, including counts of active actor roots, distinct nodes and searches if available. The switch affects other interpolation work too.
- If the low rate persists while interpolation is off and after entering a quiet interior, capture another profile before restarting. An expensive frame elsewhere would require a separate explanation.
- If opening the console alone clears the slowdown, record that outcome before changing anything else. Compare loading the same save in the current process and a fresh process.

## Evidence and limits

[Main](https://github.com/new-coke/viblivion/commit/66e2ce459e4acf46d136787665b2cb8a36159833) includes #113. [PR #115](https://github.com/new-coke/viblivion/pull/115) remained at `971ad24`. The tested snapshot `96b2061d51` contains all 28 files changed locally at the start. A later change to WaterShaderDisplacement.cpp was outside the snapshot. The scan was unchanged at the last check. All experimental code was compiled from an isolated QA include directory. No upstream changes.

| Build | Purpose |
|---|---|
| 322, 323, 329 | Optimized main, published location pilot V13335, optimized local |
| 327, 328 | Main and local diagnostic with /Od /Ob0 except one Havok file that required stock flags to link. Release defines and runtime remain. This approximates the reported Debug configuration. |
| 330, 331, 332 | Optimized diagnostic, diagnostic with only Main.cpp unoptimized, then the latter with no game diagnostics |
| 333 | Optimized [caller counters](callers.diff) layered on the diagnostic. Original scan selected. |

The [24-run ledger](runs.csv) includes exploratory and failed attempts. V13344 timed out during an exterior load. V13372, V13374 and main V13376 completed their scripts and logged quit, then failed with access violation 0xC0000005 reading 0x8. The local dumps point at executable offset 0x88E8A and main at 0x88D6A. This is a separate unresolved shutdown failure in the experimental unoptimized setup. All optimized and mixed runs in this ledger completed normally.

Each capture used headless Vulkan on an RTX 4090, 1372 × 800, HDR on, Bloom off, AA 0 and one Vulkan submission worker. The sandbox listed ten official DLC plugins. The reporter used an RTX 5090 and 61 plugins. Other sessions shared the host at times. Use the matched work counts and repeated results to interpret noisy timings. The 90 Hz shim clock drives simulation. FPS here is throughput calculated from mean real time between Vulkan presents. It does not measure physical display pacing. The [proxy sampling change](timing.diff) records real performance-counter deltas in groups of 30.

[Recompute the windows](measure.py) from the adjacent archive and ledger with Python and NumPy. Each interval uses 180 consecutive presents ending about 15 frames before its screenshot. The in-place check instead uses the interval ending just before five seconds into each phase. The procedure aligns the clocks with the median present offset. Presentation times cover the constructor body, excluding restore. The main-thread clock is virtual with the render thread disabled, so V13357 uses presentation CPU cycles and real present intervals. Caller columns use the frame nearest median scan work. The script checks that the caller breakdown reconciles for each measured diagnostic frame. 
