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
