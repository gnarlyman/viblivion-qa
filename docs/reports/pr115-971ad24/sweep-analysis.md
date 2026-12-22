# What the lower scores mean

Build 322 is main 66e2ce4. Build 323 is PR 971ad24. All measurements here use 60 FPS. A percentage point measures a comparison score, not the probability of a defect.

## UI timing · The vampire prompt

**Failed on the original timeline. Passed with a one-frame input delay.** The issue in [s_wave2_magic_vampire_shrine](../../../scenarios/scripts/s_wave2_magic_vampire_shrine.txt#L160-L166) occurs after feeding and before the bed sequence. The player has already fed. The confirmation saying that hunger was satisfied remains open. Calling this a shrine or feeding failure would put the fault at the wrong step.

The primary pairs V#12794/12795 and V#13100/13096 show the PR entering the transition one frame later. The final cursor reset aligns with transition start on main and precedes it by one frame on the PR. The PR receives the same press and release. [The original PR frame](evidence/12795-f06159.png) shows the cursor over Done. That image alone does not say where the cursor was when the button went down.

The [scratch runs](scratch.csv) use a separate database. S13270–75 replayed the same scenario through the affected part and quit after 100 seconds. The six runs logged 1,942 input events each. Only the timing of the final three cursor resets, centering move, press and release changed. The scratch mapping has different absolute script frames, so compare the events relative to the modal transition. The first trial targeted the primary timeline's event numbers and changed no matching mouse events. Its logs serve as the unshifted control.

| Shift | Main / PR | Transition starts, main / PR | Final reset | Press / release | First gameplay frame, main / PR |
|---|---|---|---:|---|---|
| 0 | [13270](evidence/feed-13270.png) / [13271](evidence/feed-13271.png) | 4521 / 4522 | 4521 | 4537 / 4541 | 4555 / still open at 4576 |
| 1 frame | 13275 / [13274](evidence/feed-13274.png) | 4521 / 4522 | 4522 | 4538 / 4542 | 4556 / 4556 |
| 6 frames | 13273 / [13272](evidence/feed-13272.png) | 4521 / 4522 | 4527 | 4543 / 4547 | 4561 / 4561 |

An independent truncated prefix had a different load alignment and reversed the early failure. Main's transition began at 4578 and the PR's at 4576. With a last reset at 4576, [main S13242](evidence/feed-13242.png) stayed open and [PR S13238](evidence/feed-13238.png) closed. A one-frame shift still missed main in S13243/13239. Both closed after six frames ([13240](evidence/feed-13240.png) / [13245](evidence/feed-13245.png)) and twelve frames (13241/13244). This is independent timing evidence. The prefix is unsuitable for a Retail score.

**Assessment.** The failure follows alignment with the modal transition and occurs on either build. A standalone mouse defect remains unverified. The experiment moved the entire gesture, so it cannot isolate cursor reset, hover or button handling. For stable QA, start the full cursor reset sequence after the dialog accepts input and check the return to gameplay before issuing the next console command. Keep the original early timing as a separate sensitivity test. The [console audit](console.md) traces the later 10% movement-stat difference and stance mismatch.

## Position and state review of all 34 first-pass declines

The [trajectory ledger](trajectories.csv) aligns each first and repeat pair on shared script frame numbers. A repeated frame number uses its last sample. Position statistics require both players in gameplay mode in the same cell. The peak includes setup and travel, while [the physics report](physics.md) uses the relevant action windows. The column for weather differences counts only rows with weather IDs on both sides. An identical endpoint alone cannot establish a matching route.

- Only three scenarios exceeded ten units of separation on both passes. This threshold helps locate outliers and has no general gameplay meaning. The [rat encounter](combat.md) peaked at 151.240 units. The vampire scenario peaked at 19.877 units with 422 mode differences per pass. The spell scenario peaked at 59.693 units for an encounter with several nearby creatures.
- In [s_spells_ranged_summon](../../../scenarios/scripts/s_spells_ranged_summon.txt), V#12836/12837 and V#13116/13117 had 81 shared gameplay samples over ten units apart per pass. Both logged AI off and identical attack presses at 4923 and 5161. At script frame 5365, main had moved to Y≈−87.4 while the PR was still near −147.0. The PR then moved, and final separation was 0.002 units. [Retail R#5528](evidence/5528-f06167.png), [main](evidence/12836-f06167.png) and [PR](evidence/12837-f06167.png) show different creature poses and framing. Collision contacts and spell damage outcomes were not logged. The temporary displacement is reproducible. A broken spell remains unverified.
- [s_wave4_bound_summon_fog_saveload](../../../scenarios/scripts/s_wave4_bound_summon_fog_saveload.txt) peaked at 278.896 units on V#12816/12817 and 0.156 on V#13106/13107. The first pair differed at the post-load wall view ([R#5846](evidence/5846-f05744.png), [main](evidence/12816-f05744.png), [PR](evidence/12817-f05744.png)). A repeatable PR-only displacement was ruled out for these runs. The other two cases whose lower scores did not repeat were magic resistance and guard arrest with jail.
- The only shared-frame cell mismatch was in s_pr16_dusk_lights_cell_cross. Main entered cell 084B at frame 784 and the PR at 785 on both passes (12958/12959 and 13166/13167). Both then crossed at frames 1370, 1385 and 1791. No missing cell transition was found. Identical script-frame cell sequences in the vampire case explain why comparing unpaused world frames overstated that mismatch.

## Rendering controls

The [interpolation ledger](interpolation.csv) includes all 20 pairs run with the physics interpolation setting off in batches 705 and 713. All 40 manifests recorded the override, headless operation, clean exits and zero capture synchronization timeouts. HDR was on, Bloom off and AA 0. A setting change can affect the two builds differently. In particular the base can change its Havok step behavior while the PR retains fixed simulation. These single off-setting pairs are diagnostic controls. They do not establish a fix.

Eight pairs gained more than five points in direct image similarity over both prior samples. They covered equip/view switching, the cell tour, quest stages, landing, dusk crossing, chase camera, door exit and the midair pause menu. The midair menu rose from 79.21% and 78.07% to 99.08%. The landing rose from 76.55% and 76.64% to 98.67%. Both builds reached the ground on the same frame in the original runs. [The original and control pause-menu captures](README.md#passed-goals-and-visual-differences) show the change in framing.

The control did little for training (49.29% to 49.30%) and reduced direct similarity on the slope (78.47% to 53.45%). The maximum slope position gap remained 0.151 units with either setting. The results do not support disabling interpolation as a general remedy. The [motion runs](README.md#passed--rendering--motion-cadence) cover continuous motion, while these still comparisons are sensitive to a shift of even one pixel.
